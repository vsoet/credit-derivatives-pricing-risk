"""Netted CDS dealer and reference default: exact event masses, bucketed cash claims."""
from __future__ import annotations

import argparse
import json
from math import exp, expm1, fsum, isfinite
from pathlib import Path

from cds import StepCurve, quarterly, _moments
from v2_cds_counterparty import replacement_value

YEAR_DAYS = 252
HORIZON = 24
COUPON = .01
RATE = .03
REF_RECOVERY = .4
DEALER_RECOVERY = .4


def daily_masses(ref_hazard, dealer_hazard, common, days=HORIZON):
    """Return dealer-default day masses; distinguish shared and ordered events.

    Three independent exponential clocks R, D, C: min(R,C) is reference
    default and min(D,C) is dealer default. Exact integrated daily event time
    probabilities; no need to pretend any two distinct clocks are tied.
    After a reference-only event the dealer retains its full marginal intensity.
    """
    if (not all(isfinite(x) for x in (ref_hazard,dealer_hazard,common))
            or not 0<=common<=min(ref_hazard,dealer_hazard)
            or type(days) is not int or days<=0):
        raise ValueError("Reduce common intensity rather than making an idiosyncratic clock negative.")
    tr = ref_hazard+dealer_hazard-common
    dt = 1/YEAR_DAYS
    total_first = _moments(tr,dt)[0]
    ref_only_until_end = (ref_hazard-common)*exp(-dealer_hazard*dt)*_moments(tr-dealer_hazard,dt)[0]
    ref_then_dealer = max(0.,(ref_hazard-common)*total_first-ref_only_until_end)
    rows=[]
    prior={}
    both=1.
    pd=-expm1(-dealer_hazard*dt)
    max_error=0.
    for d in range(1,days+1):
        rows.append((d,d,"common",both*common*total_first))
        rows.append((d,d,"reference_before_same_day",both*ref_then_dealer))
        rows.append((d,None,"dealer_first",both*(dealer_hazard-common)*total_first))
        for u,p in prior.items():
            rows.append((d,u,"reference_before_prior_day",p*pd))
        daily_pd = fsum((both*(dealer_hazard-common)*total_first,both*common*total_first,
                         both*ref_then_dealer,fsum(prior.values())*pd))
        marginal = exp(-dealer_hazard*(d-1)*dt)*pd
        max_error=max(max_error,abs(daily_pd-marginal))
        prior={u:p*(1-pd) for u,p in prior.items()}
        prior[d]=both*ref_only_until_end
        both*=exp(-tr*dt)
    if max_error>1e-14:
        raise RuntimeError("Dealer marginal daily default masses do not match the exponential curve.")
    return rows, max_error


def claim(notional, reference_day, dealer_day, settlement_lag, mark):
    """Signed USD claim in a designated legal set. Unit mark already includes accrual.

    For the study horizon neither trade has a scheduled coupon. Payments falling
    on dealer-default day remain unpaid in this model, including zero-lag ties.
    """
    if reference_day is None:
        return notional*mark
    if reference_day+settlement_lag < dealer_day:
        return 0.
    accrued = COUPON*reference_day/YEAR_DAYS
    return notional*(1-REF_RECOVERY-accrued)


def run_book(common, settlement_lag, *, same_reference, offset=750000,
             reference_hazard=.035, dealer_hazard=.025, cash_collateral=10000.):
    """Assume fixed already-held cash per netted set, or no cash under separate sets."""
    if (type(settlement_lag) is not int or settlement_lag<0 or not isfinite(offset) or offset<0
            or not isfinite(cash_collateral) or cash_collateral<0):
        raise ValueError("Need finite nonnegative amounts and nonnegative integer lag.")
    rows, error = daily_masses(reference_hazard,dealer_hazard,common)
    maturity = 5.
    times = quarterly(maturity)
    r = StepCurve((maturity,),(RATE,))
    a = StepCurve((maturity,),(reference_hazard,))
    b = StepCurve((maturity,),(.02,))
    marks = {d:tuple(replacement_value(d/YEAR_DAYS,times,r,h,COUPON,REF_RECOVERY) for h in (a,b))
             for d in range(1,HORIZON+1)}
    losses={k:[] for k in ("common","reference_before_same_day","dealer_first","reference_before_prior_day")}
    gross=[]; unsecured_net=[]; cash_loss=[]; weight_parts=[]
    for d,u,kind,w in rows:
        aa,bb=marks[d]
        claims=(claim(1e6,u,d,settlement_lag,aa),
                claim(-offset,u if same_reference else None,d,settlement_lag,aa if same_reference else bb))
        scale=exp(-RATE*d/YEAR_DAYS)*(1-DEALER_RECOVERY)*w
        pos=max(fsum(claims),0.)
        gross.append(scale*fsum(max(c,0.) for c in claims))
        unsecured_net.append(scale*pos)
        cash_loss.append(scale*max(pos-cash_collateral,0.))
        losses[kind].append(cash_loss[-1])
        weight_parts.append(w)
    return {"common_hazard":common,"reference_hazard":reference_hazard,
            "dealer_hazard":dealer_hazard,"settlement_lag_business_days":settlement_lag,
            "dealt_book":"same_reference" if same_reference else "cross_reference",
            "offset_notional_usd":offset,"cash_held_in_single_set_usd":cash_collateral,
            "marginal_reference_pd":-expm1(-reference_hazard*HORIZON/YEAR_DAYS),
            "marginal_dealer_pd":fsum(weight_parts),"max_daily_dealer_pd_error":error,
            "separate_no_cash_expected_loss_usd":fsum(gross),
            "net_no_cash_expected_loss_usd":fsum(unsecured_net),
            "net_fixed_cash_expected_loss_usd":fsum(cash_loss),
            "net_fixed_cash_by_event_usd":{k:fsum(v) for k,v in losses.items()}}


def audit():
    results=[run_book(h,lag,same_reference=same) for same in (False,True)
             for h in (0.,.0125) for lag in (0,3,10)]
    return {"scope":"synthetic bucketed cash claims and exact competing default probabilities; not market CVA",
            "horizon_business_days":HORIZON,"results":results,
            "perfect_same_reference_offset_control":run_book(.0125,3,same_reference=True,offset=1e6)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.parse_args().output.write_text(json.dumps(audit(),indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
