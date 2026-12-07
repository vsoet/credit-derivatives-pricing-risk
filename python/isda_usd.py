"""USD June-2022 CDS converter for the historical NYM SOFR reference grid."""
from bisect import bisect_right
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from math import exp, expm1, log, fsum, isfinite

from cds import _moments

DAY = timedelta(days=1)
NYM = frozenset(date(y, 6, 20) for y in (2022, 2033, 2039, 2044, 2050, 2061, 2067))


def add_months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    m += 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def business_day(d, holidays):
    return d.weekday() < 5 and d not in holidays


def following(d, holidays):
    while not business_day(d, holidays):
        d += DAY
    return d


def mod_following(d, holidays):
    f = following(d, holidays)
    if f.month == d.month:
        return f
    while not business_day(d, holidays):
        d -= DAY
    return d


def advance(d, days, holidays):
    for _ in range(days):
        d = following(d + DAY, holidays)
    return d


def _solve(fn, a, b):
    fa, fb = fn(a), fn(b)
    if fa == 0:
        return a
    if fb == 0:
        return b
    if fa * fb > 0:
        raise ValueError("No admissible root in bracket")
    for _ in range(80):
        m = (a+b)/2
        if m == a or m == b:
            return m
        v = fn(m)
        if v == 0:
            return m
        if v * fa > 0:
            a, fa = m, v
        else:
            b = m
    return (a+b)/2


@dataclass(frozen=True)
class Discount:
    dates: tuple[date, ...]
    logs: tuple[float, ...]

    def log_df(self, d):
        i = min(max(bisect_right(self.dates, d), 1), len(self.dates)-1)
        x, y = self.dates[i-1], self.dates[i]
        return self.logs[i-1] + (d-x).days/(y-x).days * (self.logs[i]-self.logs[i-1])

    def df(self, d):
        return exp(self.log_df(d))


def ois_bootstrap(trade, quotes, holidays=NYM):
    """Fit OIS par rates at T+2; modified following and annual ACT/360 cash flows."""
    spot = advance(trade, 2, holidays)
    nodes = [spot]
    logs = [0.]
    for months, quote in quotes:
        unadjusted = add_months(spot, months)
        maturity = mod_following(unadjusted, holidays)
        roll_dates = [unadjusted]
        for i in range(12, months, 12):
            roll_dates.append(add_months(unadjusted, -i))
        payments = sorted(mod_following(d, holidays) for d in roll_dates)
        accruals = [(b-a).days/360 for a, b in zip([spot]+payments[:-1], payments)]
        if maturity <= nodes[-1] or quote <= 0:
            raise ValueError("This historical fixture requires increasing maturities and positive quotes")
        if len(payments) == 1:
            ln_df = -log(1+quote*accruals[0])
        else:
            def error(log_df):
                d = Discount(tuple(nodes+[maturity]), tuple(logs+[log_df]))
                return quote*fsum(a*d.df(t) for a,t in zip(accruals,payments)) + d.df(maturity)-1
            ln_df = _solve(error, -10, 1)
        nodes.append(maturity)
        logs.append(ln_df)
    unscaled = Discount(tuple(nodes), tuple(logs))
    base = unscaled.log_df(trade)
    return Discount(unscaled.dates, tuple(x-base for x in unscaled.logs))


def cds_periods(trade, maturity, holidays=NYM):
    """Return step-in, settlement and (accrual start, end, payment) tuples."""
    if (maturity.month not in (3,6,9,12) or maturity.day != 20 or maturity <= trade):
        raise ValueError("Expected a future quarterly CDS maturity on the unadjusted 20th.")
    if not business_day(trade, holidays):
        raise ValueError("Trade date must be a business day in the specified calendar.")
    start = trade + DAY
    settlement = advance(trade, 3, holidays)
    orig = maturity
    while following(orig, holidays) > start:
        orig = add_months(orig,-3)
    a = following(orig, holidays)
    schedule = []
    while orig < maturity:
        orig = add_months(orig,3)
        pay = following(orig, holidays)
        b = maturity + DAY if orig == maturity else pay
        schedule.append((a,b,pay))
        a = b
    return start, settlement, schedule


def cds_legs(trade, maturity, curve, schedule, hazard, half_day=0.5):
    """Trade-date scheduled annuity, accrued annuity and discounted default mass."""
    def times(a, b):
        dates = [a] + [d for d in curve.dates if a < d < b and d != curve.dates[0]] + [b]
        for p, q in zip(dates, dates[1:]):
            t0, w = (p-trade).days/365, (q-p).days/365
            d0, d1 = curve.log_df(p), curve.log_df(q)
            k = (d0-d1)/w + hazard
            i0,i1 = _moments(k,w)
            weight = exp(d0-hazard*t0)*hazard
            yield p, weight*i0, weight*i1
    default_mass = fsum(ind for _,ind,_ in times(trade,maturity))
    scheduled = fsum((b-a).days/360 * curve.df(p) * exp(-hazard*((b-trade).days-1)/365)
                     for a,b,p in schedule)
    accrued = fsum(((p-(a-DAY)).days+half_day)/360*i0 + (365/360)*i1
                   for a,b,_ in schedule if b-DAY > trade
                   for p,i0,i1 in times(max(trade,a-DAY),b-DAY))
    return scheduled, accrued, default_mass


def convert(trade, maturity, curve, spread, coupon, recovery, notional, holidays=NYM, half_day=0.5):
    """Input spread and coupon in annual decimal; output positive cash paid by buyer."""
    if (not all(isfinite(x) for x in (spread,coupon,recovery,notional)) or
            min(spread,coupon) < 0 or not 0 <= recovery < 1 or notional <= 0):
        raise ValueError("Invalid spread, coupon, recovery, or notional.")
    step_in, settle, schedule = cds_periods(trade,maturity,holidays)
    accrued_days = (step_in-schedule[0][0]).days
    settlement_df = curve.df(settle)
    unit_riskless = accrued_days/360

    def value(h, running):
        a,b,dp = cds_legs(trade,maturity,curve,schedule,h,half_day)
        return (1-recovery)*dp-running*(a+b)

    h = _solve(lambda h:value(h,spread)/settlement_df+spread*unit_riskless,0.,10.)
    accrued = unit_riskless*coupon
    cash = value(h,coupon)/settlement_df
    clean = cash + accrued
    return dict(step_in=step_in.isoformat(), settlement=settle.isoformat(),
                accrued_days=accrued_days, accrued=notional*accrued, cash=notional*cash,
                upfront=clean, price=100*(1-clean), flat_hazard=h)
