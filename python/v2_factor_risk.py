"""Synthetic one-factor portfolio risk experiment, not a backtest or trading model."""
from __future__ import annotations

import json
from math import exp, sqrt
from pathlib import Path
from statistics import NormalDist
from sys import argv

import numpy as np

from cds import StepCurve
from v2_portfolio import (BASE_RATES, QUOTE_NODES, RATE, RATE_NODES, RECOVERY,
                          TRUE_HAZARD, Position, audit as portfolio, marks)

SEEDS = (191251, 191252, 191253)
COUNTS = (1600, 3200, 3200)
REGIMES = (
    dict(default_prob=(.015,.030), correlation=.25, factor_vol=.17, idio_vol=.12, rate_sd=.004),
    dict(default_prob=(.015,.030), correlation=.25, factor_vol=.17, idio_vol=.12, rate_sd=.004),
    dict(default_prob=(.015,.030), correlation=.60, factor_vol=.34, idio_vol=.20, rate_sd=.007),
)
# One-time overlay entry costs in USD per fixture position at unit scale.
COST = np.array([190.,230.,45.,55.])
MAX_SCALE = 1.5


def default_cash(pos):
    return pos.amount * (RECOVERY[pos.reference] if pos.kind=="CLN" else 1-RECOVERY[pos.reference])


def simulate(positions, count, seed, parameters):
    rng=np.random.default_rng(seed)
    z=rng.normal(size=(count,4))
    rhos=parameters["correlation"]
    latent=sqrt(rhos)*z[:,[0]]+sqrt(1-rhos)*z[:,1:3]
    cut=np.array([NormalDist().inv_cdf(p) for p in parameters["default_prob"]])
    default=latent < cut
    # Negative common state means wider credit and a partly larger rates move.
    # The shock weights are assumed scenario probabilities, not inferred from CDS.
    hazard_moves=np.exp(np.clip(-parameters["factor_vol"]*z[:,[0]]
                                 -parameters["idio_vol"]*z[:,1:3],-2.5,2.5))
    rate_moves=parameters["rate_sd"]*(.30*z[:,0]+sqrt(1-.30**2)*z[:,3])
    curves={k:StepCurve(QUOTE_NODES,h) for k,h in TRUE_HAZARD.items()}
    base=marks(positions,RATE,curves)
    pnl=np.empty((count,len(positions)))
    for i in range(count):
        disc=StepCurve(RATE_NODES,tuple(r+float(rate_moves[i]) for r in BASE_RATES))
        hazard={name:StepCurve(QUOTE_NODES,tuple(float(h*hazard_moves[i,j]) for h in TRUE_HAZARD[name]))
                for j,name in enumerate(TRUE_HAZARD)}
        val=marks(positions,disc,hazard)
        flags=dict(zip(TRUE_HAZARD,default[i]))
        for j,p in enumerate(positions):
            if p.reference is not None and flags[p.reference]:
                val[p.label]=default_cash(p)
            pnl[i,j]=val[p.label]-base[p.label]
    return pnl, default, rate_moves


def fit_hedge(pnl):
    """Minimize training mean square net P&L plus a small ridge, constrained scales."""
    y=pnl[:,:2].sum(axis=1)/1000.
    X=(pnl[:,2:]-COST)/1000.
    n=len(y)
    ridge=.04
    A=(X.T@X)/n+ridge*np.eye(X.shape[1])
    b=(X.T@y)/n
    L=float(np.linalg.eigvalsh(A)[-1])
    x=np.zeros(X.shape[1])
    for it in range(1,15001):
        nx=np.clip(x-(A@x+b)/L,0.,MAX_SCALE)
        if np.max(np.abs(nx-x))<5e-10:
            x=nx
            break
        x=nx
    else:
        raise ArithmeticError("Training hedge solver did not converge")
    residual=np.max(np.abs(x-np.clip(x-(A@x+b)/L,0.,MAX_SCALE)))
    if residual > 1e-8:
        raise ArithmeticError("Training projected-gradient residual is too large")
    return x,it,float(residual)


def pnl_result(pnl, weights):
    notes=pnl[:,:2].sum(axis=1)
    return notes+pnl[:,2:]@weights-COST@weights


def tail_metrics(pnl):
    loss=-pnl
    n=int(np.ceil(.05*len(pnl)))
    worst=np.sort(loss)[-n:]
    return dict(mean=float(pnl.mean()), standard_deviation=float(pnl.std(ddof=1)),
                rms=float(np.sqrt(np.mean(pnl**2))), worst=float(loss.max()),
                var95_loss=float(worst[0]), expected_shortfall95_loss=float(worst.mean()))


def paired(p, q):
    """Descriptive paired uncertainty for squared P&L difference, not model error."""
    diff=p*p-q*q
    se=float(np.std(diff,ddof=1)/sqrt(len(diff)))
    avg=float(np.mean(diff))
    return dict(mean_squared_pnl_delta_usd2=avg, monte_carlo_se_usd2=se,
                approximate_95pct_interval_usd2=[avg-1.96*se,avg+1.96*se])


def audit():
    positions=[Position(**p) for p in portfolio()["positions"]]
    training,*_=simulate(positions,COUNTS[0],SEEDS[0],REGIMES[0])
    weight,it,residual=fit_hedge(training)
    options={"unhedged":np.zeros(4),"fixed_cds":np.array([1.,1.,1.,0.]),
             "fixed_cds_and_rate":np.ones(4),"trained_constrained":weight}
    checks={}
    scenarios={}
    for label,num,seed,regime in zip(("baseline_holdout","dependency_and_volatility_stress"),
                                    COUNTS[1:],SEEDS[1:],REGIMES[1:]):
        pnl,flags,rate_moves=simulate(positions,num,seed,regime)
        res={name:pnl_result(pnl,w) for name,w in options.items()}
        p=regime["default_prob"]
        observed=flags.mean(axis=0)
        checks[label+"_marginal_default_frequency"]=all(abs(x-y)<5*sqrt(y*(1-y)/num)
                                                       for x,y in zip(observed,p))
        checks[label+"_unhedged_matches_position_sum"]=np.array_equal(res["unhedged"],pnl[:,:2].sum(axis=1))
        checks[label+"_all_marks_finite"]=np.isfinite(pnl).all()
        # Separate path-level holdings and cost; reconciliation must not depend on scenario.
        checks[label+"_hedge_contributes_signed_pnl"]=all(np.max(np.abs(
            (res[name]-res["unhedged"])-(pnl[:,2:]@w-COST@w)))<1e-7 for name,w in options.items())
        scenarios[label]=dict(seed=seed, trials=num, parameters=regime,
                              default_counts=flags.sum(axis=0).tolist(),
                              joint_default_count=int(np.all(flags,axis=1).sum()),
                              realized_rate_shock_sd_bp=float(rate_moves.std(ddof=1)*1e4),
                              performance={n:tail_metrics(x) for n,x in res.items()},
                              paired_trained_vs_fixed_credit_rates=paired(res["trained_constrained"],
                                                                         res["fixed_cds_and_rate"]))
    checks["weights_bounded"]=bool((0<=weight).all() and (weight<=MAX_SCALE).all())
    checks["fixed_seed_partitions_disjoint"]=len(set(SEEDS))==len(SEEDS)
    return dict(scope="Synthetic same-time jump and mark scenarios; assumed scenario probabilities, no net return claim.",
                training_seed=SEEDS[0],training_trials=COUNTS[0],training_parameters=REGIMES[0],
                overlay_order=[p.label for p in positions[2:]], scales={k:v.tolist() for k,v in options.items()},
                entry_costs_usd_at_unit_scale=COST.tolist(),
                entry_costs_usd={k:float(COST@v) for k,v in options.items()},
                solver_iterations=it,projected_residual=residual,
                test=scenarios,gates={k:bool(v) for k,v in checks.items()})


if __name__=="__main__":
    a=audit()
    if not all(a["gates"].values()):
        raise SystemExit(f"Failed factor stress checks: {a['gates']}")
    data=json.dumps(a,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        with Path(argv[1]).open("x",encoding="utf-8") as out:
            out.write(data)
    else:
        print(data,end="")
