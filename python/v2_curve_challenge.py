"""Locked synthetic challenge: generator has quarter hazards, fitter only five knots."""
from __future__ import annotations

import json
import sys
from math import sin
from pathlib import Path

import numpy as np

from cds import CalibrationError, StepCurve, bootstrap, quarterly
from v2_noisy_calibration import Quote, NODES, QuarterlyCurve, fit_quotes
from validate import quadrature

SEED=35112026
TRIALS=20
CENTRAL=(1.,2.,3.,4.,5.,6.,7.,8.,9.,10.)
HELD=(1.5,2.5,3.5,4.5,5.5,6.5,8.5,9.5)
TRUE_NODES=quarterly(10.)
RATES=(.029,.031,.034,.038,.040)
MIN_SUCCESS=.95
CLEAN_MAX_INCREMENT_BP=.30
CONTAMINATED_REL_IMPROVEMENT=.10


def true_spreads(levels, discount, recovery, tenors):
    vals=[]
    for t in tenors:
        a, ad, b=quadrature(quarterly(t),TRUE_NODES,levels,discount.nodes,discount.levels)
        vals.append(1e4*(1-recovery)*b/(a+ad))
    return np.array(vals)


def compare():
    rng=np.random.default_rng(SEED)
    rows=[]
    discount=StepCurve(NODES,RATES)
    for trial in range(TRIALS):
        intercept, slope, phase = rng.uniform(.012,.028),rng.uniform(-.00055,.0011),rng.uniform(0,6.28)
        jump_at=rng.choice([2.25,4.25,7.75])
        jump=rng.uniform(.004,.013)
        levels=tuple(float(max(.002,intercept+slope*t+.004*sin(1.4*t+phase)
                               +jump*(t>=jump_at))) for t in TRUE_NODES)
        recovery=(.30,.40,.50)[trial%3]
        target=true_spreads(levels,discount,recovery,CENTRAL+HELD)
        observed, truth = target[:len(CENTRAL)], target[len(CENTRAL):]
        widths=np.linspace(1.5,4.0,len(CENTRAL))
        base_noise=rng.normal(0,widths/3)
        outlier_idx=int(rng.integers(1,len(CENTRAL)-1))
        jump_bp=float(rng.choice([-1.,1.])*rng.uniform(20.,48.))
        for regime in ("clean","contaminated"):
            mid=observed.copy()+base_noise
            if regime=="contaminated":
                mid[outlier_idx]+=jump_bp
            quotes=[Quote(t,float(x-w/2),float(x+w/2)) for t,x,w in zip(CENTRAL,mid,widths)]
            if min(x.bid_bp for x in quotes) < 0:
                rows.append(dict(trial=trial,regime=regime,method="fixture",
                                 status="inadmissible_generated_negative_bid"))
                # Do not silently clip data or make one method see different inputs.
                continue
            for method,k in (("huber",1.5),("weighted_l2",None),("exact_midpoints",None)):
                try:
                    if method=="exact_midpoints":
                        node_quotes=[float(mid[CENTRAL.index(t)]/1e4) for t in NODES]
                        values=bootstrap(NODES,node_quotes,discount,recovery).levels
                    else:
                        f=fit_quotes(quotes,discount,recovery,knots=NODES,huber_k=k)
                        if not f.converged or f.weighted_jacobian_rank<len(NODES):
                            rows.append(dict(trial=trial,regime=regime,method=method,status="rejected_fit"))
                            continue
                        values=f.hazards
                except (ValueError,CalibrationError) as e:
                    rows.append(dict(trial=trial,regime=regime,method=method,status="rejected_fit",reason=str(e)))
                    continue
                estimate=QuarterlyCurve(NODES,HELD,discount,recovery).par_bp(values)
                err=float(np.sqrt(np.mean((estimate-truth)**2)))
                rows.append(dict(trial=trial,regime=regime,method=method,status="priced",
                                 rmse_bp=err,recovery=recovery,outlier_tenor=CENTRAL[outlier_idx]
                                 if regime=="contaminated" else None))
    summaries={}
    gates={}
    for regime in ("clean","contaminated"):
        cohort=[r for r in rows if r["regime"]==regime]
        sam={}
        for method in ("huber","weighted_l2","exact_midpoints"):
            vals={r["trial"]:r["rmse_bp"] for r in cohort if r["method"]==method and r["status"]=="priced"}
            sam[method]=vals
        bootrng=np.random.default_rng(SEED+int(regime=="contaminated")+11)
        paired={}
        for baseline in ("weighted_l2","exact_midpoints"):
            common=sorted(set(sam["huber"])&set(sam[baseline]))
            if not common:
                paired[baseline]={"n":0}
                continue
            x=np.array([sam["huber"][i] for i in common])
            y=np.array([sam[baseline][i] for i in common])
            delta=x-y
            inds=bootrng.integers(0,len(common),(1000,len(common)))
            paired[baseline]=dict(n=len(common),rmse_bp_delta_median=float(np.median(delta)),
                                  median_rmse_bp_robust=float(np.median(x)),
                                  median_rmse_bp_comparator=float(np.median(y)),
                                  mean_delta_bootstrap_ci_bp=np.quantile(delta[inds].mean(axis=1),
                                                                         [.025,.975]).tolist())
        summaries[regime]=dict(attempted=TRIALS,
            fits={k:dict(success=len(v),median_bp=float(np.median(list(v.values()))) if v else None)
                  for k,v in sam.items()},matches=paired)
        gates[regime+"_success"]=len(sam["huber"])/TRIALS >= MIN_SUCCESS
        ref=paired["weighted_l2"]
        if regime=="clean":
            gates["clean_noninferiority"]=ref["n"]>0 and ref["rmse_bp_delta_median"]<=CLEAN_MAX_INCREMENT_BP
        else:
            gates["contaminated_effect_size"]=ref["n"]>0 and (ref["median_rmse_bp_robust"]
                 <= (1-CONTAMINATED_REL_IMPROVEMENT)*ref["median_rmse_bp_comparator"])
            gates["contaminated_interval_below_zero"]=ref["n"]>0 and ref["mean_delta_bootstrap_ci_bp"][1]<0
    return dict(scope="Synthetic held-out shape mismatch; no market accuracy or promotion claim.",
                seed=SEED,trial_count=TRIALS,model_knots_years=NODES,generator_knots_years=TRUE_NODES,
                heldout_tenors=HELD, thresholds=dict(min_success=MIN_SUCCESS,
                    clean_max_increment_bp=CLEAN_MAX_INCREMENT_BP,
                    contaminated_relative_improvement=CONTAMINATED_REL_IMPROVEMENT),
                summaries=summaries,experimental_gates={k:bool(v) for k,v in gates.items()},rows=rows)


if __name__=="__main__":
    result=json.dumps(compare(),indent=2,allow_nan=False)+"\n"
    if len(sys.argv)==2:
        with Path(sys.argv[1]).open("x",encoding="utf-8") as output:
            output.write(result)
    else:
        print(result,end="")
