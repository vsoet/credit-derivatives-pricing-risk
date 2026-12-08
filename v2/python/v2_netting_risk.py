"""Finite-tree dealer wrong-way risk with CDS revaluation; synthetic research only."""
from __future__ import annotations

import argparse
from itertools import product
import json
from math import exp, expm1, fsum
from pathlib import Path

from cds import StepCurve, quarterly
from v2_cds_counterparty import replacement_value
from v2_netting import MarginTerms, closeout


DAYS_PER_YEAR = 252
HORIZON = 24
TRANSITIONS = (1, 7, 13, 19)
LAGS = (0, 2, 5)
DEALER_HAZARD = 0.02
RECOVERY = 0.40
DISCOUNT_RATE = 0.03
MARGIN = MarginTerms(10000, 5000, 1, 1)
# Notional signs are protection directions; synthetic flat hazards change by regime.
BOOK = ((2_000_000, 5.0, .010, .018, .055),
        (-1_250_000, 3.0, .008, .014, .035))


def state(day, history):
    return history[sum(u <= day for u in TRANSITIONS)-1] if day >= TRANSITIONS[0] else 0


def tree(stress_entry=.2, stress_persistence=.75):
    if not (0 <= stress_entry <= 1 and 0 <= stress_persistence <= 1):
        raise ValueError("transition probabilities must lie in [0,1]")
    for history in product((0,1), repeat=len(TRANSITIONS)):
        prior, probability = 0, 1.0
        for current in history:
            q = stress_persistence if prior else stress_entry
            probability *= q if current else (1-q)
            prior = current
        yield history, probability


def marks_for(history):
    rows = []
    for day in range(HORIZON+max(LAGS)+1):
        t = day / DAYS_PER_YEAR
        high = state(day,history)
        row = []
        for notional,maturity,coupon,h_calm,h_stress in BOOK:
            r = StepCurve((maturity,), (DISCOUNT_RATE,))
            h = StepCurve((maturity,), (h_stress if high else h_calm,))
            row.append(notional * replacement_value(t, quarterly(maturity), r, h, coupon, .4))
        rows.append(row)
    return rows


def conditional_defaults(histories, probabilities, multiplier):
    """Exact joint mass by history and default day, preserving dealer marginal.

    Conditional hazard on day d is k[d] times current state multiplier. k[d]
    is solved on joint survivor masses, not on the unconditional stress mix.
    The latent Markov path continues after dealer default for close-out marks.
    The conditional intensity uses only the present regime, not future nodes.
    """
    if multiplier not in (1, 4):
        raise ValueError("use locked dependence variants 1x or 4x")
    remaining = list(probabilities)
    columns, errors, stress_mass = [], [], []
    for day in range(1,HORIZON+1):
        target = exp(-DEALER_HAZARD*(day-1)/DAYS_PER_YEAR)*(-expm1(-DEALER_HAZARD/DAYS_PER_YEAR))
        scale = [multiplier if state(day,h) else 1 for h in histories]
        if multiplier == 1:
            base = DEALER_HAZARD/DAYS_PER_YEAR
        else:
            low, high = 0.0, DEALER_HAZARD/DAYS_PER_YEAR*2
            for _ in range(62):
                mid = (low+high)/2
                actual = fsum(w*(-expm1(-mid*m)) for w,m in zip(remaining,scale))
                if actual < target:
                    low = mid
                else:
                    high = mid
            base = (low+high)/2
        col = [w*(-expm1(-base*m)) for w,m in zip(remaining,scale)]
        errors.append(abs(fsum(col)-target))
        stress_mass.append(fsum(x for x,h in zip(col,histories) if state(day,h)))
        remaining = [w-x for w,x in zip(remaining,col)]
        columns.append(col)
    return columns, remaining, max(errors), fsum(stress_mass)


def audit():
    leaves = list(tree())
    histories, probabilities = zip(*leaves)
    marks = [marks_for(h) for h in histories]
    target_pd = -expm1(-DEALER_HAZARD*HORIZON/DAYS_PER_YEAR)
    cases = {}
    for label, multiplier in (("independent",1),("wrong_way",4)):
        defaults, remaining, max_error, stress_mass = conditional_defaults(histories,probabilities,multiplier)
        default_prob = fsum(x for col in defaults for x in col)
        row = []
        for gap in LAGS:
            values = {"separate_no_vm":[], "net_no_vm":[], "net_lagged_vm":[]}
            for day, col in enumerate(defaults,1):
                d = day+gap
                df = exp(-DISCOUNT_RATE*d/DAYS_PER_YEAR)
                for path,mass in zip(marks,col):
                    gross = (1-RECOVERY)*fsum(max(x,0) for x in path[d])
                    net = closeout(path,default_day=day,close_day=d,recovery=RECOVERY).default_loss
                    vm = closeout(path,default_day=day,close_day=d,recovery=RECOVERY,terms=MARGIN).default_loss
                    if not 0 <= vm <= net <= gross+1e-8:
                        raise RuntimeError("Exposure ordering failed in a tree state")
                    for key,loss in zip(values,(gross,net,vm)):
                        values[key].append(df*mass*loss)
            pv = {key:fsum(x) for key,x in values.items()}
            row.append({"closeout_lag_business_days":gap,"expected_discounted_loss_usd":pv,
                        "conditional_discounted_loss_usd":{k:v/default_prob for k,v in pv.items()}})
        if (max_error > 1e-14 or abs(default_prob-target_pd)>1e-14
                or abs(fsum(remaining)+default_prob-1)>1e-14):
            raise RuntimeError("Marginal daily dealer curve or joint mass not reproduced")
        cases[label] = {"stress_dealer_multiplier":multiplier,"max_daily_pd_error":max_error,
                       "default_probability":default_prob,
                       "fraction_of_defaults_in_stress":stress_mass/default_prob,"results":row}
    return {"scope":"exact synthetic dealer-loss experiment conditional on reference survival; not market CVA",
            "tree_leaves":len(leaves),"transition_days":TRANSITIONS,"horizon_business_days":HORIZON,
            "p_stress_entry":.2,"p_stress_persistence":.75,"synthetic_dealer_hazard_annual":DEALER_HAZARD,
            "dealer_recovery":RECOVERY,"risk_free_rate":DISCOUNT_RATE,"independent_expected_pd":target_pd,
            "arms":cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    opts = parser.parse_args()
    opts.output.write_text(json.dumps(audit(),indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
