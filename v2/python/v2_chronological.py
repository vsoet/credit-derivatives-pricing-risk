"""Synthetic chronological hedge comparison: event cash flows and lagged fills."""
from __future__ import annotations

import json
from pathlib import Path
from sys import argv
from math import exp, fsum, sqrt, log1p, expm1
from statistics import NormalDist

import numpy as np

from cds import StepCurve, cds_legs, quarterly
from v2_portfolio import (BASE_RATES, QUOTE_NODES, RATE_NODES, RECOVERY, TRUE_HAZARD,
                          Position, audit as portfolio)
from v2_factor_risk import tail_metrics

NAMES=("Aster","Birch")
MONTHS=24
PATHS=128
SEED=2026120801
INITIAL_CASH=2_000_000.
FIXED=np.ones(4)
ONE_WAY_COST=np.array([190.,230.,45.,55.])  # USD per unit overlay change


def shift(t,nodes,levels):
    after=[(x-t,r) for x,r in zip(nodes,levels) if x>t]
    return StepCurve(tuple(x for x,_ in after),tuple(r for _,r in after))


def dirty(t,p,rates,hazards,alive):
    if t>=p.maturity-1e-13:
        return 0.
    r=shift(t,RATE_NODES,rates)
    if p.kind=="ZCB":
        return p.amount*r.factor(p.maturity-t)
    if not alive[NAMES.index(p.reference)]:
        return 0.
    h=shift(t,QUOTE_NODES,hazards[NAMES.index(p.reference)])
    full=quarterly(p.maturity)
    last=max((0.,*(x for x in full if x<=t+1e-13)))
    rem=tuple(x-t for x in full if x>t+1e-13)
    elapsed=max(0.,t-last)
    legs=cds_legs(rem,r,h)
    first_survival=r.factor(rem[0])*h.factor(rem[0])
    first_default=cds_legs(rem[:1],r,h).discounted_default
    a0=legs.scheduled_annuity+elapsed*first_survival
    rr=RECOVERY[p.reference]
    if p.kind=="CLN":
        return p.amount*(p.coupon*a0+r.factor(rem[-1])*h.factor(rem[-1])+rr*legs.discounted_default)
    premium=a0+legs.default_annuity+elapsed*first_default
    return p.amount*((1-rr)*legs.discounted_default-p.coupon*premium)


def pay(i,p,live_before,new_fail):
    if p.kind=="ZCB" or i/12>p.maturity+1e-13:
        return 0.
    idx=NAMES.index(p.reference)
    if not live_before[idx]:
        return 0.
    if new_fail[idx]:
        elapsed=((i-1)%3+1)/12
        rr=RECOVERY[p.reference]
        return p.amount*(rr if p.kind=="CLN" else 1-rr-p.coupon*elapsed)
    if i%3==0:
        return p.amount*p.coupon/4*(1 if p.kind=="CLN" else -1)
    return 0.


def shelf(positions,seed=SEED,paths=PATHS,stress=False):
    """Freeze market curves, coupon/default cash flows and signal snapshots by date."""
    rng=np.random.default_rng(seed)
    z=rng.normal(size=(paths,MONTHS,4))
    bidask_rng=np.random.default_rng(seed+61)
    observed_noise=bidask_rng.normal(0,.055,(paths,MONTHS+1,2))
    extra=np.zeros((paths,MONTHS+1,3))
    val=np.zeros((paths,MONTHS+1,len(positions)))
    flows=np.zeros_like(val)
    active=np.ones_like(val,dtype=bool)
    borrow=np.ones((paths,MONTHS+1))
    costs=np.ones((paths,MONTHS+1))
    failures=np.zeros((paths,2),dtype=bool)
    sigma=.17 if stress else .105
    annual=(.035,.065) if stress else (.015,.030)
    threshold=np.array([NormalDist().inv_cdf(-expm1(log1p(-p)/12)) for p in annual])
    beta=.6 if stress else .33
    for k in range(paths):
        alive=np.ones(2,dtype=bool)
        logs=np.zeros(2)
        dr=0.
        val[k,0]=[dirty(0.,p,BASE_RATES,tuple(TRUE_HAZARD.values()),alive) for p in positions]
        extra[k,0,:2]=observed_noise[k,0]
        for i in range(1,MONTHS+1):
            common,aa,bb,rshock=z[k,i-1]
            specific=np.array([aa,bb])
            new_fail=alive&((sqrt(beta)*common+sqrt(1-beta)*specific)<threshold)
            flows[k,i]=[pay(i,p,alive,new_fail) for p in positions]
            borrow[k,i]=exp((BASE_RATES[0]+dr)/12.)
            logs=np.clip(.86*logs-sigma*(.65*common+.76*specific),-1.,1.5)
            dr=float(np.clip(.82*dr+(.005 if stress else .003)*rshock,-.024,.043))
            alive=alive&~new_fail
            hazards=tuple(tuple(x*exp(l) for x in TRUE_HAZARD[n]) for n,l in zip(NAMES,logs))
            rates=tuple(x+dr for x in BASE_RATES)
            val[k,i]=[dirty(i/12,p,rates,hazards,alive) for p in positions]
            active[k,i]=[i/12<p.maturity-1e-13 and (p.kind=="ZCB" or alive[NAMES.index(p.reference)]) for p in positions]
            extra[k,i]=[*list(logs+observed_noise[k,i]),dr]
            costs[k,i]=1+.7*max(0.,float(logs.max()))
        failures[k]=~alive
    return val,flows,active,borrow,costs,extra,failures


def desired(rule,previous_signal):
    if rule=="unhedged":
        return np.zeros(4)
    if rule=="fixed":
        return FIXED.copy()
    if rule!="lagged":
        raise ValueError("Unknown hedge policy")
    a,b,r=previous_signal
    return np.array([np.clip(1+.65*a,.65,1.4),np.clip(1+.85*b,.65,1.45),
                     np.clip(1-1.35*b,0,1.25),np.clip(1+18*r,.75,1.45)])


def ledger(one,rule,cost_scale=1.,rebalance_every=1):
    if type(rebalance_every) is not int or rebalance_every < 1 or cost_scale < 0:
        raise ValueError("Positive rebalance cadence and nonnegative cost scale required")
    val,flows,live,borrow,multipliers,signals=one
    initial=np.r_[np.ones(2),np.zeros(val.shape[1]-2)]
    holdings=initial.copy()
    cash=INITIAL_CASH-float(holdings@val[0])
    trail=[]
    total_fee=exact_error=turnover=0.
    for i in range(len(val)):
        before_cash=cash*borrow[i]+float(holdings@flows[i])
        # Coupons/default cash flows are credited on the previous holdings, then
        # terminated positions are removed without transacting at a fake mark.
        pre=holdings*live[i]
        wealth_before=before_cash+float(pre@val[i])
        targets=np.r_[np.ones(2), desired("fixed" if i==0 and rule=="lagged" else rule,
                                       signals[max(0,i-1)])]*live[i]
        if i and i%rebalance_every:
            targets=pre
        change=targets-pre
        fee=float(np.abs(change[2:])@ONE_WAY_COST)*multipliers[i]*cost_scale
        cash=before_cash-float(change@val[i])-fee
        value=cash+float(targets@val[i])
        exact_error=max(exact_error,abs(value-(wealth_before-fee)))
        trail.append(value)
        holdings=targets
        total_fee+=fee
        turnover+=float(np.abs(change[2:]).sum())
    return np.array(trail),total_fee,turnover,exact_error


def audit():
    pos=[Position(**p) for p in portfolio()["positions"]]
    metrics={}
    gates={}
    for label,flag,seed in (("normal",False,SEED),("stress",True,SEED+1)):
        vals,flows,active,borrow,costs,signals,failed=shelf(pos,seed=seed,stress=flag)
        rows={}
        for policy in ("unhedged","fixed","lagged"):
            pnl=[]
            excess=[]
            fees=[]
            turns=[]
            daily=[]
            errors=[]
            for path in range(PATHS):
                data=(vals[path],flows[path],active[path],borrow[path],costs[path],signals[path])
                wealth,fee,turn,e=ledger(data,policy)
                pnl.append(wealth[-1]-INITIAL_CASH)
                excess.append(wealth[-1]-INITIAL_CASH*float(np.prod(borrow[path])))
                fees.append(fee)
                turns.append(turn)
                peak=np.maximum.accumulate(np.r_[INITIAL_CASH,wealth])
                daily.append(float(np.max(peak[1:]-wealth)))
                errors.append(e)
            rows[policy]=dict(terminal=tail_metrics(np.array(pnl)),
                              terminal_over_cash=tail_metrics(np.array(excess)),mean_fees=float(np.mean(fees)),
                              mean_overlay_unit_turnover=float(np.mean(turns)),
                              mean_max_drawdown=float(np.mean(daily)),
                              max_rebalance_accounting_error=max(errors))
        gates[label+"_accounting"]=max(p["max_rebalance_accounting_error"] for p in rows.values())<1e-7
        gates[label+"_fixed_turnover_vs_adaptive"]=rows["fixed"]["mean_overlay_unit_turnover"]==4. and rows["lagged"]["mean_overlay_unit_turnover"]>=4.
        # A final-day observed signal is unavailable for that day's execution.
        data=(vals[0],flows[0],active[0],borrow[0],costs[0],signals[0])
        changed=data[-1].copy()
        changed[-1]+=10
        gates[label+"_no_final_signal_lookahead"]=np.array_equal(ledger(data,"lagged")[0],
                                                   ledger((*data[:-1],changed),"lagged")[0])
        metrics[label]=dict(seed=seed,paths=PATHS,two_year_default_counts=failed.sum(axis=0).tolist(),
                            annual_default_inputs=[.035,.065] if flag else [.015,.030],
                            policies=rows)
    return dict(scope="Synthetic monthly chronological replay, no live return or execution claim",
                months=MONTHS, initial_wealth=INITIAL_CASH,
                one_way_entry_cost_per_fixture_unit=ONE_WAY_COST.tolist(),
                policy="Use previous close signal only; next close fills; no trading after termination.",
                financing="Prior one-month USD risk-free proxy for borrowing/lending, symmetric.",
                paths=metrics,gates={k:bool(v) for k,v in gates.items()})


if __name__=="__main__":
    a=audit()
    if not all(a["gates"].values()):
        raise SystemExit(f"Chronological audit gate failure: {a['gates']}")
    data=json.dumps(a,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        with Path(argv[1]).open("x",encoding="utf-8") as out:
            out.write(data)
    else:
        print(data,end="")
