"""Revalue the synthetic dealer-loss tree with transition-aware CDS marks."""
from __future__ import annotations

import argparse
import json
from math import exp, fsum, isfinite
from pathlib import Path

from cds import _moments, quarterly
from v2_netting import closeout
from v2_netting_risk import (
    BOOK, DAYS_PER_YEAR, DISCOUNT_RATE, HORIZON, LAGS, MARGIN, RECOVERY,
    conditional_defaults, marks_for, state, tree,
)


def marks_backward(maturity, coupon, hazards, *, entry=.2, persistence=.75,
                   discount_rate=DISCOUNT_RATE, recovery=.4):
    """Signed buyer marks per USD, conditioned on current regime and reference survival.

    Transitions occur at day 1 and each sixth day thereafter. Each business-day
    interval uses its starting day's known regime until the next day begins.
    Quarterly cashflows are settled on the grid exactly. The within-day hazard,
    discount and linear accrued coupon integral are continuous, not discretized.
    """
    quarterly(maturity)
    if (len(hazards)!=2 or not all(isfinite(x) and x>=0 for x in (*hazards,coupon))
            or not isfinite(discount_rate) or not 0<=recovery<=1
            or not 0<=entry<=1 or not 0<=persistence<=1):
        raise ValueError("Invalid hazard, coupon, discount, recovery or transition parameter")
    end = int(maturity * DAYS_PER_YEAR)
    quarter = DAYS_PER_YEAR//4
    dt = 1/DAYS_PER_YEAR
    kernels = [_moments(discount_rate+h,dt) for h in hazards]
    dfs = [exp(-(discount_rate+h)*dt) for h in hazards]
    values = [(0.,0.)]*(end+1)
    for day in range(end-1,-1,-1):
        pay = coupon/4 if (day+1)%quarter==0 else 0
        accrue = (day%quarter)*dt
        result = []
        for s,h in enumerate(hazards):
            j0,j1 = kernels[s]
            now = h*((1-recovery)*j0-coupon*(accrue*j0+j1))
            nxt = values[day+1]
            q = (entry if s==0 else persistence) if day%6==0 else s
            result.append(now + dfs[s]*((1-q)*nxt[0]+q*nxt[1]-pay))
        values[day] = tuple(result)
    return values


def audit():
    leaves = list(tree())
    histories, weights = zip(*leaves)
    frozen = [marks_for(h) for h in histories]
    values = [(notional, marks_backward(maturity,coupon,(lo,hi)))
              for notional,maturity,coupon,lo,hi in BOOK]
    matched, matched_coupons = [], []
    for idx,(notional,maturity,coupon,lo,hi) in enumerate(BOOK):
        now = values[idx][1][0][0]
        response = marks_backward(maturity,coupon+.01,(lo,hi))[0][0]-now
        adjusted = coupon+.01*(frozen[0][0][idx]/notional-now)/response
        matched_coupons.append(adjusted)
        matched.append((notional,marks_backward(maturity,adjusted,(lo,hi))))
    def scenario_marks(table):
        return [[[notional*v[day][state(day,h)] for notional,v in table]
                 for day in range(HORIZON+max(LAGS)+1)] for h in histories]
    dynamic, matched_paths = scenario_marks(values), scenario_marks(matched)
    alignment_error = max(abs(a-b) for a,b in zip(frozen[0][0],matched_paths[0][0]))
    if alignment_error>1e-7:
        raise RuntimeError("Matched initial clean PV check failed")
    pd = {}
    for arm_code in (1,4):
        cols, _, e, _ = conditional_defaults(histories,weights,arm_code)
        if e>1e-14:
            raise RuntimeError("marginal default probability check failed")
        pd[arm_code] = cols
    rows = []
    for name,paths in (("frozen_regime",frozen),("transition_aware",dynamic),
                       ("transition_aware_matched_day0",matched_paths)):
        for gap in LAGS:
            def pv(weight_columns, terms):
                return fsum(mass*exp(-DISCOUNT_RATE*(day+gap)/DAYS_PER_YEAR)*
                            closeout(path,default_day=day,close_day=day+gap,
                                     recovery=RECOVERY,terms=terms).default_loss
                            for day,col in enumerate(weight_columns,1)
                            for path,mass in zip(paths,col))
            for tag,terms in (("net_no_vm",None),("net_cash_vm",MARGIN)):
                x,y=pv(pd[1],terms),pv(pd[4],terms)
                rows.append({"mark_model":name,"lag_business_days":gap,"policy":tag,
                             "independent_loss_usd":x,"dependent_loss_usd":y,
                             "dependent_minus_independent_usd":y-x})
    return {"scope":"synthetic, conditional on reference survival over exposure horizon; not market CVA",
            "same_joint_dealer_weights_in_both_mark_models":True,
            "day_0_clean_counterparty_book_mark_usd":{
                "frozen":fsum(frozen[0][0]),"transition_aware":fsum(dynamic[0][0]),
                "transition_aware_matched_day0":fsum(matched_paths[0][0])},
            "matched_coupons_bps":[10000*c for c in matched_coupons],
            "max_initial_trade_match_error_usd":alignment_error,
            "rows":rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(audit(),indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
