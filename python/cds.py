"""Synthetic CDS valuation. Times in years; rates in decimals; buyer PV per unit."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from math import exp, expm1, factorial, fsum, isfinite
from typing import Sequence


def _validate_nodes(nodes: tuple[float, ...]) -> None:
    if not nodes or any(not isfinite(t) or t <= 0 for t in nodes):
        raise ValueError("Nodes must be finite and strictly positive.")
    if any(a >= b for a, b in zip(nodes, nodes[1:])):
        raise ValueError("Nodes must be strictly increasing.")


@dataclass(frozen=True)
class StepCurve:
    """Constant level on each interval (previous node, node]; no extrapolation."""

    nodes: tuple[float, ...]
    levels: tuple[float, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "levels", tuple(self.levels))
        _validate_nodes(self.nodes)
        if len(self.nodes) != len(self.levels) or not all(map(isfinite, self.levels)):
            raise ValueError("Provide one finite level per node.")

    def _index(self, t: float) -> int:
        if not isfinite(t) or not 0 <= t <= self.nodes[-1]:
            raise ValueError("Time outside curve domain.")
        return bisect_left(self.nodes, t)

    def value(self, t: float) -> float:
        return self.levels[self._index(t)]

    def integral(self, t: float) -> float:
        i = self._index(t)
        starts = (0.0,) + self.nodes
        return fsum(self.levels[j] * (min(t, self.nodes[j]) - starts[j])
                    for j in range(i + 1))

    def factor(self, t: float) -> float:
        return exp(-self.integral(t))


def quarterly(maturity: float) -> tuple[float, ...]:
    """Return aligned synthetic quarterly dates, with no stubs."""
    if not isfinite(maturity) or maturity <= 0 or not (4.0 * maturity).is_integer():
        raise ValueError("Maturity must be a positive multiple of 0.25 years.")
    return tuple(i / 4 for i in range(1, int(4 * maturity) + 1))


def _moments(k: float, width: float) -> tuple[float, float]:
    """Integrals of e^-ku and u e^-ku over [0,width], stable at k=0."""
    x = k * width
    if abs(x) < 0.1:
        # Expand e^-xy on 0<=y<=1 before integrating; 12 terms at |x|<0.1.
        terms = [(-x)**j / factorial(j) for j in range(12)]
        return (width * fsum(a / (j + 1) for j, a in enumerate(terms)),
                width**2 * fsum(a / (j + 2) for j, a in enumerate(terms)))
    return -expm1(-x) / k, (-expm1(-x) - x * exp(-x)) / k**2


@dataclass(frozen=True)
class Legs:
    scheduled_annuity: float
    default_annuity: float
    discounted_default: float

    @property
    def annuity(self) -> float:
        return self.scheduled_annuity + self.default_annuity

    def par_spread(self, recovery: float) -> float:
        _check_recovery(recovery)
        return (1 - recovery) * self.discounted_default / self.annuity

    def buyer_pv(self, coupon: float, recovery: float, notional: float = 1.0) -> float:
        _check_recovery(recovery)
        if not isfinite(coupon) or coupon < 0 or not isfinite(notional) or notional <= 0:
            raise ValueError("Coupon must be nonnegative and notional strictly positive.")
        return notional * ((1 - recovery) * self.discounted_default - coupon * self.annuity)


def _check_recovery(recovery: float) -> None:
    if not 0 <= recovery < 1:
        raise ValueError("Recovery must belong to [0, 1).")


def cds_legs(schedule: Sequence[float], rate: StepCurve, hazard: StepCurve) -> Legs:
    dates = tuple(schedule)
    _validate_nodes(dates)
    if any(h < 0 for h in hazard.levels):
        raise ValueError("Hazard cannot be negative.")
    if dates[-1] > min(rate.nodes[-1], hazard.nodes[-1]):
        raise ValueError("Both curves must cover CDS maturity.")
    breaks = sorted(set(rate.nodes + hazard.nodes))
    scheduled, accrued, defaulted = [], [], []
    for start, end in zip((0.0,) + dates, dates):
        scheduled.append((end - start) * rate.factor(end) * hazard.factor(end))
        cuts = [start] + [t for t in breaks if start < t < end] + [end]
        for left, right in zip(cuts, cuts[1:]):
            # Right endpoint selects the segment, not a floating-point midpoint.
            h = hazard.value(right)
            if h == 0:
                continue
            i0, i1 = _moments(rate.value(right) + h, right - left)
            weight = h * rate.factor(left) * hazard.factor(left)
            defaulted.append(weight * i0)
            # Accrual starts at the coupon period boundary, not at a curve knot.
            accrued.append(weight * ((left - start) * i0 + i1))
    return Legs(fsum(scheduled), fsum(accrued), fsum(defaulted))


class CalibrationError(ValueError):
    """No admissible fit was bracketed for a calibration node."""


def bootstrap(tenors: Sequence[float], spreads: Sequence[float],
              rate: StepCurve, recovery: float, *,
              hazard_cap: float = 10.0, pv_tolerance: float = 1e-13) -> StepCurve:
    """Fit one nonnegative hazard at a time; raise on an unbracketed node."""
    _check_recovery(recovery)
    nodes, quotes = tuple(tenors), tuple(spreads)
    _validate_nodes(nodes)
    if len(quotes) != len(nodes) or any(not isfinite(s) or s < 0 for s in quotes):
        raise ValueError("Provide a finite nonnegative par spread for each tenor.")
    if not isfinite(hazard_cap) or hazard_cap <= 0 or not 0 < pv_tolerance <= 1e-10:
        raise ValueError("Invalid bootstrap cap or PV tolerance.")
    if nodes[-1] > rate.nodes[-1]:
        raise ValueError("Discount curve must cover all calibration tenors.")
    levels: list[float] = []
    for i, (t, s) in enumerate(zip(nodes, quotes)):
        schedule = quarterly(t)

        def residual(x: float) -> float:
            curve = StepCurve(nodes[:i + 1], tuple(levels) + (x,))
            return cds_legs(schedule, rate, curve).buyer_pv(s, recovery)

        lo, hi = 0.0, min(0.1, hazard_cap)
        flo = residual(lo)
        if abs(flo) <= pv_tolerance:
            levels.append(0.0)
            continue
        if flo > 0:
            raise CalibrationError(f"{t:g}y: quote below attainable minimum at zero segment hazard.")
        fhi = residual(hi)
        while fhi < 0 and hi < hazard_cap:
            hi = min(2 * hi, hazard_cap)
            fhi = residual(hi)
        if fhi < -pv_tolerance:
            raise CalibrationError(f"{t:g}y: no sign-changing fit up to hazard cap {hazard_cap:g}.")
        if abs(fhi) <= pv_tolerance:
            levels.append(hi)
            continue
        # Bisection needs a sign-changing bracket, not a derivative.
        for _ in range(100):
            mid = lo + (hi - lo) / 2
            fmid = residual(mid)
            if abs(fmid) <= pv_tolerance:
                levels.append(mid)
                break
            if fmid < 0:
                lo = mid
            else:
                hi = mid
        else:
            raise CalibrationError(f"{t:g}y: root did not meet PV tolerance.")
    return StepCurve(nodes, tuple(levels))
