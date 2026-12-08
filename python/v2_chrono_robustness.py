"""Frozen sensitivity experiment for the chronological hedge, no tuning."""
from __future__ import annotations

import json
from pathlib import Path
from sys import argv

import numpy as np

from v2_chronological import INITIAL_CASH, ledger, shelf
from v2_portfolio import Position, audit as portfolio

PATHS=512
COSTS=(0.,1.,2.)
CADENCES=(1,3)
SEEDS=(91330201,91330202)


def expected_shortfall(pnl):
    count=int(np.ceil(.05*len(pnl)))
    return float(-np.sort(pnl)[:count].mean())


def evaluate():
    positions=[Position(**p) for p in portfolio()["positions"]]
    results={}
    errors=[]
    for label,regime,seed in zip(("independent_normal","independent_stress"),(False,True),SEEDS):
        marks,flows,active,carry,spread,signal,failed=shelf(positions,seed,paths=PATHS,stress=regime)
        principal=INITIAL_CASH*np.prod(carry,axis=1)
        cohorts={}
        bootstrap_rng=np.random.default_rng(seed+781)
        idx=bootstrap_rng.integers(0,PATHS,(600,PATHS))
        for scale in COSTS:
            def path_results(policy,months):
                terminal=[]; fees=[]
                for i in range(PATHS):
                    o=ledger((marks[i],flows[i],active[i],carry[i],spread[i],signal[i]),
                             policy,cost_scale=scale,rebalance_every=months)
                    terminal.append(o[0][-1]-principal[i])
                    fees.append(o[1])
                    errors.append(o[3])
                return np.array(terminal),float(np.mean(fees))
            fixed,fixed_fee=path_results("fixed",1)
            variants={}
            for cadence in CADENCES:
                adaptive,fee=path_results("lagged",cadence)
                delta=np.array([expected_shortfall(adaptive[ix])-expected_shortfall(fixed[ix]) for ix in idx])
                variants[str(cadence)]=dict(adaptive_es95_loss=expected_shortfall(adaptive),
                    paired_es95_delta=expected_shortfall(adaptive)-expected_shortfall(fixed),
                    paired_es95_delta_ci=np.quantile(delta,[.025,.975]).tolist(),
                    mean_pnl_over_cash_delta=float(np.mean(adaptive-fixed)),mean_fee=fee)
            cohorts[str(scale)]=dict(fixed_es95_loss=expected_shortfall(fixed),fixed_fee=fixed_fee,
                                     adaptive_by_rebalance_months=variants)
        results[label]=dict(cost_multipliers=cohorts,paths=PATHS,seed=seed,
                            default_counts=failed.sum(axis=0).tolist())
    if max(errors)>1e-7:
        raise ArithmeticError("Accounting mismatch in sensitivity experiment")
    return dict(scope="Independent synthetic calendar stress; point estimates and paired resampling, not a real backtest.",
                policy_tuned_on_holdout=False,check_max_accounting_error=max(errors),cohorts=results)


if __name__=="__main__":
    result=json.dumps(evaluate(),indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        with Path(argv[1]).open("x",encoding="utf-8") as output:
            output.write(result)
    else:
        print(result,end="")
