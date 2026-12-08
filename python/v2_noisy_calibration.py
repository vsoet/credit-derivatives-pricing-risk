"""Synthetic noisy USD CDS quote experiments under aligned quarterly conventions.

Prices in the fit are conventional synthetic par spreads, not ISDA converter quotes.
All externally supplied discount and recovery assumptions are conditional inputs.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import factorial, isfinite
from pathlib import Path
import json
import sys

import numpy as np

from cds import CalibrationError, StepCurve, bootstrap, cds_legs, quarterly

NODES = (1., 3., 5., 7., 10.)
OBSERVED = tuple(float(i) for i in range(1, 11))
HELD_OUT = (1.5, 2.5, 4.5, 6.5, 8.5, 9.5)
LOG_BOUNDS = np.log((1e-5, 2.0))
HUBER_K = 1.5
SMOOTHING = 0.4
MIN_SCALE_BP = 0.25
SEED = 784123
TRIALS = 24


@dataclass(frozen=True)
class Quote:
    years: float
    bid_bp: float | None
    ask_bp: float | None


@dataclass(frozen=True)
class Fit:
    hazards: tuple[float, ...]
    objective: float
    iterations: int
    converged: bool
    observations: int
    weighted_jacobian_rank: int
    weighted_jacobian_sigma_min: float
    flagged_tenors: tuple[float, ...]
    at_hazard_bound: bool


def _dates(values):
    ts = np.asarray(values, dtype=float)
    if (ts.ndim != 1 or not ts.size or not np.isfinite(ts).all() or
            np.any(ts <= 0.) or np.any(ts*4 != np.round(ts*4))):
        raise ValueError("Maturities must be positive quarterly year fractions")
    return np.round(ts*4).astype(int)


class QuarterlyCurve:
    """Vectorized par spread using flat or quarter-aligned fixed forward rates."""

    def __init__(self, knots, maturities, rate, recovery):
        self.knots = tuple(knots)
        ends = _dates(self.knots)
        if not np.all(np.diff(ends) > 0):
            raise ValueError("Curve knots must be strictly increasing")
        self.indices = _dates(maturities) - 1
        nq = int(max(self.indices)) + 1
        if nq > ends[-1]:
            raise ValueError("Hazard curve must cover observations")
        if isinstance(rate, StepCurve):
            rate_ends = _dates(rate.nodes)
            if nq > rate_ends[-1] or any(not -.25 <= r <= 1. for r in rate.levels):
                raise ValueError("Discount curve must cover observations and have supported forward rates")
            rate = np.asarray(rate.levels)[np.searchsorted(rate_ends, np.arange(1, nq+1), side="left")]
        elif not isfinite(rate) or not -.25 <= rate <= 1.:
            raise ValueError("Flat discount rate outside supported range")
        if not isfinite(recovery) or not 0 <= recovery < 1:
            raise ValueError("Fixed reference recovery must be in [0,1)")
        self.r, self.rho = rate, recovery
        self.segment = np.searchsorted(ends, np.arange(1, nq+1), side="left")

    def par_bp(self, hazards):
        hazards = np.asarray(hazards, dtype=float)
        if (hazards.shape != (len(self.knots),) or not np.isfinite(hazards).all()
                or (hazards < 0).any()):
            raise ValueError("One nonnegative finite hazard is required per segment")
        h = hazards[self.segment]
        w = .25
        x = w*(self.r+h)
        rt = np.cumsum(x)
        beginning = np.exp(-np.r_[0.,rt[:-1]])
        ending = np.exp(-rt)
        i0 = np.empty_like(x)
        i1 = np.empty_like(x)
        small = np.abs(x) < .1
        z = x[small]
        u = x[~small]
        i0[small] = sum((-z)**j/(factorial(j)*(j+1)) for j in range(12))
        i1[small] = sum((-z)**j/(factorial(j)*(j+2)) for j in range(12))
        i0[~small] = -np.expm1(-u)/u
        i1[~small] = (-np.expm1(-u)-u*np.exp(-u))/(u*u)
        prot = np.cumsum(w * h * beginning * i0)
        ann = np.cumsum(w * ending + w*w * h * beginning * i1)
        return 1e4 * (1-self.rho) * prot[self.indices] / ann[self.indices]


def _arrays(quotes, knots):
    q = tuple(quotes)
    if not q:
        raise ValueError("No quotes supplied")
    dates = _dates([r.years for r in q])
    if dates.max() > _dates(knots)[-1] or len(set(dates)) != len(q):
        raise ValueError("Duplicate tenors or quotes outside model support")
    ts, mid, sd = [], [], []
    for x in sorted(q, key=lambda x:x.years):
        b,a = x.bid_bp,x.ask_bp
        if b is None and a is None:
            continue
        if b is None or a is None or not (isfinite(b) and isfinite(a) and 0 <= b <= a):
            raise ValueError(f"Invalid or crossed bid/ask at {x.years:g}y")
        ts.append(x.years)
        mid.append((b+a)/2)
        sd.append(max((a-b)/2,MIN_SCALE_BP))
    if not ts:
        raise ValueError("All calibration quotes are missing")
    return np.array(ts), np.array(mid), np.array(sd)


def _jac(fun, x):
    step = 1e-5
    basis = step*np.eye(len(x))
    return np.column_stack([(fun(x+d)-fun(x-d))/(2*step) for d in basis])


def fit_quotes(quotes, rate, recovery, *, knots=NODES, huber_k=HUBER_K,
               smoothing=SMOOTHING, max_iter=250):
    """Bounded log-hazard IRLS. Huber K=None gives the comparable weighted L2 fit.

    Missing rows are omitted. Crossed, partial or duplicate rows are rejected.
    A weak fixed anchor makes sparse fits well-defined, not identified by the market.
    The returned rank refers to the data Jacobian only (prior not counted).
    """
    knots = tuple(knots)
    if (huber_k is not None and (not isfinite(huber_k) or huber_k <= 0)
            or not isfinite(smoothing) or smoothing < 0 or max_iter < 1):
        raise ValueError("Invalid loss, smoothing, or iteration cap")
    ts,med,scale = _arrays(quotes,knots)
    market = QuarterlyCurve(knots,ts,rate,recovery)
    n = len(knots)
    eye = np.eye(n)
    # Divide differences by elapsed segment midpoint distance, then penalize slope change.
    ends = np.array(knots)
    centres = (np.r_[0.,ends[:-1]]+ends)/2
    gaps = np.diff(centres)
    roughness = np.diff(np.diff(eye,axis=0)/gaps[:,None],axis=0) if n >= 3 else np.empty((0,n))
    anchor = np.log(np.clip(np.median(med)/1e4/(1-recovery),.00005,1.))
    pen = np.vstack([np.sqrt(smoothing)*roughness, .03*eye])
    centre = np.full(n,anchor)

    def residual(theta):
        return (market.par_bp(np.exp(theta))-med)/scale

    def loss(r, z):
        if huber_k is None:
            m = np.dot(r,r)/2
        else:
            a = np.abs(r)
            m = np.sum(np.where(a <= huber_k,.5*a*a,huber_k*(a-.5*huber_k)))
        return float(m + np.dot(z,z)/2)

    x = centre.copy()
    converged = False
    for niter in range(1,max_iter+1):
        r,z = residual(x),pen@(x-centre)
        cost = loss(r,z)
        j = _jac(residual,x)
        if huber_k is None:
            root_weight = np.ones_like(r)
        else:
            root_weight = np.sqrt(huber_k/np.maximum(huber_k,np.abs(r)))
        J = np.vstack([j*root_weight[:,None],pen])
        v = np.r_[r*root_weight,z]
        grad = J.T@v
        free = ~(((x <= LOG_BOUNDS[0]+1e-12) & (grad > 0)) |
                 ((x >= LOG_BOUNDS[1]-1e-12) & (grad < 0)))
        if not free.any() or np.max(np.abs(grad[free])) < 1e-6:
            converged = True
            break
        dx = np.zeros_like(x)
        dx[free] = np.linalg.lstsq(J[:,free],-v,rcond=None)[0]
        if np.max(np.abs(dx)) < 1e-8:
            converged = True
            break
        accepted = False
        for shrink in (.5**k for k in range(20)):
            trial = np.clip(x+shrink*dx,*LOG_BOUNDS)
            updated = loss(residual(trial),pen@(trial-centre))
            if updated < cost:
                x = trial
                accepted = True
                if cost-updated <= 1e-12*(1+cost) and np.max(np.abs(shrink*dx)) < 1e-5:
                    converged = True
                break
        if not accepted or converged:
            # Numerical stationarity without a measurable objective decrease.
            converged = converged or np.max(np.abs(dx)) < 1e-6
            break
    r = residual(x)
    sj = np.linalg.svd(_jac(residual,x),compute_uv=False)
    rank = int(np.count_nonzero(sj > sj[0]*1e-8)) if sj[0] else 0
    return Fit(tuple(np.exp(x)),loss(r,pen@(x-centre)),niter,converged,len(ts),rank,
               float(sj[-1]) if rank==n else 0.,
               tuple(float(t) for t,v in zip(ts,r) if abs(v)>3.),
               bool(np.any(np.isclose(x,LOG_BOUNDS[0],atol=1e-9)) or
                    np.any(np.isclose(x,LOG_BOUNDS[1],atol=1e-9))))


def interpolate_bootstrap(quotes, rate, recovery, knots=NODES):
    """Baseline: fit the five node midpoints exactly; ignore redundant maturities."""
    ts,med,_ = _arrays(quotes,knots)
    by_tenor = dict(zip(ts,med))
    if any(t not in by_tenor for t in knots):
        missing = [t for t in knots if t not in by_tenor]
        raise CalibrationError(f"missing calibration-node quotes: {missing}")
    discount = StepCurve((knots[-1],),(rate,))
    return bootstrap(knots,[by_tenor[t]/1e4 for t in knots],discount,recovery).levels


def _truth(knots, hazards, rate, recovery, maturities):
    credit = StepCurve(knots,tuple(hazards))
    risk_free = StepCurve((knots[-1],),(rate,))
    return np.array([1e4*cds_legs(quarterly(t),risk_free,credit).par_spread(recovery)
                     for t in maturities])


def simulate(seed=SEED, trials=TRIALS):
    """Paired seeded known-truth and out-of-maturity validation; no real data."""
    if trials < 1:
        raise ValueError("At least one trial is required")
    rng = np.random.default_rng(seed)
    scenarios = ("clean", "noisy", "missing", "contaminated")
    methods = ("midpoint_bootstrap", "width_wls", "width_huber")
    rows, fixtures = [], []
    for trial in range(trials):
        # Paired, positive, nonmonotone latent intensity paths with known truth.
        envelope = rng.uniform(.007,.039)*np.exp(np.cumsum(rng.normal(0,.23,len(NODES))))
        rate,rho = rng.uniform(.01,.06),rng.uniform(.20,.55)
        truth = _truth(NODES,envelope,rate,rho,OBSERVED)
        target = _truth(NODES,envelope,rate,rho,HELD_OUT)
        true_holdout = QuarterlyCurve(NODES,HELD_OUT,rate,rho)
        width = (1.25+.4*np.sqrt(OBSERVED)+.012*truth)*rng.uniform(.6,1.8,len(OBSERVED))
        noise = rng.normal(0,.8,len(OBSERVED))*width
        missing = sorted(int(x) for x in rng.choice(np.arange(len(OBSERVED)),size=2,replace=False))
        outlier = int(rng.integers(0,len(OBSERVED)))
        outlier_sign = 1 if trial%2 else -1
        for scenario in scenarios:
            mids = truth.copy() if scenario == "clean" else truth+noise
            if scenario == "contaminated":
                signed = outlier_sign if mids[outlier] > 13*width[outlier]+.01 else 1
                mids[outlier] += signed*12*width[outlier]
            quotes = [Quote(t,None,None) if scenario=="missing" and i in missing else
                      Quote(t,max(.01,m-w),max(.02,m+w)) for i,(t,m,w) in
                      enumerate(zip(OBSERVED,mids,width))]
            fixtures.append({"trial":trial,"scenario":scenario,
                             "quote_rows_bp":[[q.years,q.bid_bp,q.ask_bp] for q in quotes],
                             "true_heldout_par_bp":target.tolist()})
            for method in methods:
                item = {"trial":trial,"scenario":scenario,"method":method,
                        "rate":rate,"fixed_recovery":rho,"true_hazard":envelope.tolist(),
                        "missing_tenors":[OBSERVED[i] for i in missing] if scenario=="missing" else [],
                        "contaminated_tenor":OBSERVED[outlier] if scenario=="contaminated" else None}
                try:
                    if method=="midpoint_bootstrap":
                        fit_h = interpolate_bootstrap(quotes,rate,rho)
                    else:
                        fit = fit_quotes(quotes,rate,rho,huber_k=None if method=="width_wls" else HUBER_K)
                        item.update(iterations=fit.iterations, fitted_rank=fit.weighted_jacobian_rank,
                                    at_hazard_bound=fit.at_hazard_bound, flagged_tenors=fit.flagged_tenors)
                        if not fit.converged:
                            raise CalibrationError("optimizer did not converge")
                        fit_h=fit.hazards
                    pred = true_holdout.par_bp(fit_h)
                    item.update(status="pass",fitted_hazard=list(fit_h),
                                heldout_rmse_bp=float(np.sqrt(np.mean((pred-target)**2))),
                                hazard_rmse_bp=float(1e4*np.sqrt(np.mean((np.array(fit_h)-envelope)**2))))
                except CalibrationError as exc:
                    item.update(status="failed",reason=str(exc))
                rows.append(item)
    summaries = []
    paired = []
    paired_tie_bp = 1e-4
    for scenario in scenarios:
        for method in methods:
            selected = [r for r in rows if r["scenario"]==scenario and r["method"]==method]
            ok = [r for r in selected if r["status"]=="pass"]
            summary = {"scenario":scenario,"method":method,"n_success":len(ok),"n_failed":len(selected)-len(ok)}
            for key in ("heldout_rmse_bp","hazard_rmse_bp"):
                vals = [r[key] for r in ok]
                summary[f"median_{key}"] = float(np.median(vals)) if vals else None
                summary[f"p90_{key}"] = float(np.quantile(vals,.9)) if vals else None
            summaries.append(summary)
        huber = {r["trial"]:r["heldout_rmse_bp"] for r in rows if r["scenario"]==scenario
                 and r["method"]=="width_huber" and r["status"]=="pass"}
        for baseline in methods[:-1]:
            other = {r["trial"]:r["heldout_rmse_bp"] for r in rows if r["scenario"]==scenario
                     and r["method"]==baseline and r["status"]=="pass"}
            d = np.array([huber[k]-other[k] for k in sorted(huber.keys() & other.keys())])
            paired.append({"scenario":scenario,"comparison":f"width_huber minus {baseline}",
                           "both_success":len(d),
                           "huber_better":int(np.count_nonzero(d < -paired_tie_bp)),
                           "huber_worse":int(np.count_nonzero(d > paired_tie_bp)),
                           "ties":int(np.count_nonzero(np.abs(d) <= paired_tie_bp)),
                           "mean_heldout_rmse_delta_bp":float(np.mean(d)) if len(d) else None,
                           "median_heldout_rmse_delta_bp":float(np.median(d)) if len(d) else None})
    return {"seed":seed,"trials_per_scenario":trials,"knots":NODES,"training_tenors":OBSERVED,
            "heldout_tenors":HELD_OUT,"huber_k":HUBER_K,"roughness_weight":SMOOTHING,
            "quote_width_floor_bp":MIN_SCALE_BP,"paired_tie_bp":paired_tie_bp,
            "summaries":summaries,"paired":paired,
            "fixtures":fixtures,"trials":rows,"conditional_recovery_check":recovery_sensitivity()}



def recovery_sensitivity():
    """Illustrate reduced-form recovery/hazard confounding without fitting recovery."""
    r, true_rho = .03, .4
    true_h = (.012,.018,.014,.025,.028)
    mids = _truth(NODES,true_h,r,true_rho,OBSERVED)
    quotes = [Quote(t,x-2,x+2) for t,x in zip(OBSERVED,mids)]
    results = []
    for fixed_recovery in (.25,.40,.55):
        fit = fit_quotes(quotes,r,fixed_recovery)
        m = QuarterlyCurve(NODES,OBSERVED,r,fixed_recovery).par_bp(fit.hazards)
        results.append({"fixed_recovery":fixed_recovery,"hazards":list(fit.hazards),
                         "converged":fit.converged,
                         "observed_fit_rmse_bp":float(np.sqrt(np.mean((m-mids)**2)))})
    return {"rate":r,"generating_recovery":true_rho,"generating_hazards":list(true_h),
            "same_quote_rows":results}


if __name__=="__main__":
    result=json.dumps(simulate(),indent=2,allow_nan=False)+"\n"
    if len(sys.argv)==2:
        Path(sys.argv[1]).write_text(result,encoding="utf-8")
    else:
        print(result,end="")
