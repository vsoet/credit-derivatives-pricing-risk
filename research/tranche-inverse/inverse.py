"""Synthetic 125-name tranche inversion, coherent loss law and Gaussian base quotes."""
from functools import lru_cache
from pathlib import Path
import argparse
import csv
import json
import numpy as np
from scipy.optimize import brentq, least_squares, linprog, minimize, minimize_scalar
from scipy.special import roots_legendre, roots_hermitenorm, gammaincinv, ndtr, ndtri, gammaln, xlogy, xlog1py


N=125
K=np.arange(N+1)
LGD=.60
L=LGD*K/N
H=.016
PD=-np.expm1(-5*H)
T=np.arange(1,21)*.25
P=-np.expm1(-H*T)
RATE=.03
D=np.exp(-RATE*T)
DET=np.array([0.,.03,.07,.10,.15,.30])
COUPONS=np.array([.05,.01,.01,.01,.01])
HALF=np.array([12.,9.,8.,7.,6.])
NOISE=np.array([4.,-3.,1.5,-2.,2.])
E=np.stack((np.ones(N+1),K/N))
MEAN=np.array([1.,PD])

def binomial(k,n,p):
    # Stable at probabilities rounded to either endpoint, including k=0 or k=n.
    nk=np.maximum(n-k,0)
    logc=gammaln(n+1)-gammaln(k+1)-gammaln(nk+1)
    logp=xlogy(k,p)+xlog1py(nk,-p)
    return np.where(k<=n,np.exp(logc+logp),0.)

def payoff(a,d):
    if not 0<=a<d<=LGD:
        raise ValueError("invalid tranche")
    return np.clip((L-a)/(d-a),0.,1.)

def cashlegs(etl):
    return np.diff(etl,axis=0,prepend=np.zeros_like(etl[:1])).T@D,.25*(1-etl).T@D

@lru_cache(maxsize=1)
def kernels():
    # Binomial thinning of final exchangeable default count conditional on K.
    return np.stack([binomial(K[None,:],K[:,None],t/PD) for t in P])

def etl_operator(a,d):
    return kernels()@payoff(a,d)

def quote_operator(a,d,c):
    protection,annuity=cashlegs(etl_operator(a,d))
    return (protection-c*annuity)*1e4

A=np.stack([quote_operator(a,d,c) for a,d,c in zip(DET[:-1],DET[1:],COUPONS)])
HELD=quote_operator(.30,.60,.01)

@lru_cache(maxsize=8)
def uniform_quadrature(n):
    splits=np.array([0.,1e-8,1e-6,1e-4,.003,.02,.1,.3,.6,.85,.97,.995,.9999,1.])
    x,w=roots_legendre(n)
    h=np.diff(splits)/2
    return (splits[:-1,None]+h[:,None]*(1+x)).ravel(),(h[:,None]*w).ravel()

def clayton(theta,n=24):
    if theta<0:
        raise ValueError("theta must be nonnegative")
    if theta==0:
        return binomial(K,N,PD)
    u,w=uniform_quadrature(n)
    v=gammaincinv(1./theta,u)
    q=np.exp(-v*np.expm1(-theta*np.log(PD)))
    return w@binomial(K,N,q[:,None])

def mixture(lo,hi,w,n=24):
    return (1-w)*clayton(lo,n)+w*clayton(hi,n)

@lru_cache(maxsize=8)
def normal_quadrature(n):
    nodes,weights=roots_hermitenorm(n)
    return nodes,weights/np.sqrt(2*np.pi)

@lru_cache(maxsize=1024)
def gaussian_equity(rho,n=220):
    x,w=normal_quadrature(n)
    q=ndtr((ndtri(P)[:,None]-np.sqrt(rho)*x)/np.sqrt(1-rho))
    laws=np.einsum("j,tjk->tk",w,binomial(K,N,q[:,:,None]))
    return laws@np.minimum(L[:,None],DET)

def base_skew(mids,n=220):
    # Detachment-specific equity loss amounts; sequentially strip attachments.
    root_rows=[]
    equity=np.zeros((len(T),len(DET)))
    grid=np.linspace(0.,.98,161)
    for j,(a,d,c,mid) in enumerate(zip(DET[:-1],DET[1:],COUPONS,mids)):
        def err(r):
            series=(gaussian_equity(float(r),n)[:,j+1]-equity[:,j])/(d-a)
            prot,ann=cashlegs(series)
            return float(1e4*(prot-c*ann)-mid)
        y=[err(r) for r in grid]
        roots=[]
        for lo,hi,fl,fh in zip(grid[:-1],grid[1:],y[:-1],y[1:]):
            if fl==0:
                roots.append(float(lo))
            elif fl*fh<0:
                roots.append(float(brentq(err,lo,hi,xtol=1e-12)))
        if y[-1]==0:
            roots.append(float(grid[-1]))
        root_rows.append(dict(detachment=float(d),bracketed_roots=roots,grid_residual_min_bp=min(y),
                              grid_residual_max_bp=max(y),selected_rho=roots[0] if roots else None))
        if not roots:
            return dict(nodes=root_rows,audits=None)
        equity[:,j+1]=gaussian_equity(roots[0],n)[:,j+1]
    slopes=np.diff(equity,axis=1)/np.diff(DET)
    reprice=[]
    for j,c in enumerate(COUPONS):
        prot,ann=cashlegs(slopes[:,j])
        reprice.append(float((prot-c*ann)*1e4-mids[j]))
    return dict(nodes=root_rows,audits=dict(min_tranche_etl=float(slopes.min()),
            max_tranche_etl=float(slopes.max()),min_calendar_etl_change=float(np.diff(slopes,axis=0).min()),
            max_strike_convexity_violation=float(max(0,np.diff(slopes,axis=1).max())),
            reprice_errors_bp=reprice))

def polytope(mids,half=HALF):
    return np.r_[A,-A],np.r_[mids+half,-mids+half]

def lp(c,mids,half=HALF):
    G,b=polytope(mids,half)
    return linprog(c,A_ub=G,b_ub=b,A_eq=E,b_eq=MEAN,bounds=(0,None),method="highs")

def check(p,mids,half=HALF,quote_tol=2e-6):
    if p.min() < -2e-9 or np.max(abs(E@p-MEAN)) > 2e-9:
        raise ValueError("invalid mass or moment")
    if np.max(abs(A@p-mids)-half) > quote_tol:
        raise ValueError("outside quote bands")

def regularized(mids,prior,lam=.04):
    start=lp(np.zeros(N+1),mids)
    if not start.success:
        raise ValueError("quote bands infeasible under the chosen loss clock and marginals")
    B=A/HALF[:,None]
    y=mids/HALF
    G,b=polytope(mids)
    G=G/np.r_[HALF,HALF][:,None]
    b=b/np.r_[HALF,HALF]
    # Strictly convex diagonal Tikhonov penalty with positive prior floor.
    weights=lam/(prior+.001)
    def loss(p):
        r=B@p-y
        delta=p-prior
        return .5*((r@r)+(weights*delta)@delta)
    def jac(p):
        return B.T@(B@p-y)+weights*(p-prior)
    cons=[dict(type="eq",fun=lambda p:E@p-MEAN,jac=lambda p:E),
          dict(type="ineq",fun=lambda p:b-G@p,jac=lambda p:-G)]
    fit=minimize(loss,start.x,jac=jac,method="SLSQP",bounds=[(0.,1.)]*(N+1),constraints=cons,
                 options=dict(ftol=1e-11,maxiter=650))
    if not fit.success:
        raise RuntimeError(fit.message)
    check(fit.x,mids)
    # Convex certificate: linearize objective at fit and minimize over full feasible set.
    v=jac(fit.x)
    oracle=lp(v,mids)
    if not oracle.success:
        raise RuntimeError(oracle.message)
    gap=max(0.,float(v@(fit.x-oracle.x)))
    if gap>3e-5:
        raise RuntimeError(f"convex objective certificate too loose: {gap}")
    return fit.x,dict(loss=loss(fit.x),convex_objective_gap=gap)

def parametric(mids):
    def score(p):
        return (A@p-mids)/HALF
    single=minimize_scalar(lambda theta:np.sum(score(clayton(theta))**2),
                           bounds=(.001,3.),method="bounded",options={"xatol":1e-10})
    if not single.success:
        raise RuntimeError(single.message)
    # Ordered parameters via hi=lo+delta. Multiple starts check local minima.
    def law(x):
        lo,delta,w=x
        return mixture(lo,lo+delta,w)
    fits=[least_squares(lambda x:score(law(x)),x,bounds=([.02,.01,.001],[1.4,1.6,.999]),
            ftol=2e-12,xtol=2e-12,gtol=2e-10) for x in ([.15,.7,.2],[.45,1.,.5],[.8,.5,.6],[.25,1.35,.3])]
    fit=min(fits,key=lambda a:a.cost)
    if not fit.success:
        raise RuntimeError(fit.message)
    lo,delta,w=fit.x
    sv=np.linalg.svd(fit.jac,compute_uv=False)
    return dict(single_clayton=(clayton(single.x),dict(theta=single.x)),
                mixture_clayton=(law(fit.x),dict(theta_low=lo,theta_high=lo+delta,high_weight=w,
                scaled_jacobian_singular_values=sv.tolist(),multistart_objectives=[2*r.cost for r in fits])))

def interval(obj,mids,half=HALF):
    results=[]
    for sign in (1,-1):
        r=lp(sign*obj,mids,half)
        if not r.success:
            raise RuntimeError(r.message)
        check(r.x,mids,half)
        results.append(r.x)
    return (float(obj@results[0]),float(obj@results[1])),results

def minimal_band_expansion(mids):
    # Nonnegative common multiplier of quoted half-widths (infimum can be zero).
    G,b=polytope(mids,np.zeros_like(HALF))
    r=linprog(np.r_[np.zeros(N+1),1.],A_ub=np.column_stack((G,-np.r_[HALF,HALF])),
              b_ub=b,A_eq=np.column_stack((E,np.zeros(2))),b_eq=MEAN,method="highs",
              options={"primal_feasibility_tolerance":1e-9,"dual_feasibility_tolerance":1e-9})
    if not r.success:
        raise RuntimeError(r.message)
    check(r.x[:-1],mids,HALF*r.x[-1],quote_tol=5e-5)
    return float(r.x[-1])

def law_metrics(p,mids):
    quote=A@p
    return dict(quotes_bp=quote.tolist(),max_mid_error_bp=float(max(abs(quote-mids))),
        max_band_violation_bp=float(max(0,max(abs(quote-mids)-HALF))),
        pd=float(E[1]@p),p_loss_gt_30=float((L>.30)@p),p_loss_gt_45=float((L>.45)@p),
        heldout_30_60_etl=float(payoff(.30,.60)@p),heldout_30_60_upfront_bp=float(HELD@p))

def run():
    truth=mixture(.33,1.45,.32,96)
    true_quotes=A@truth
    mids=true_quotes+NOISE
    mild=clayton(.15); systemic=clayton(1.8)
    models={"truth":(truth,{}),"regularized_mild_prior":regularized(mids,mild),
            "regularized_systemic_prior":regularized(mids,systemic),**parametric(mids)}
    bounds={}
    witnesses={}
    for label,obj in (("p_loss_gt_30",1.*(L>.30)),("p_loss_gt_45",1.*(L>.45)),
                       ("heldout_upfront_bp",HELD),("heldout_etl",payoff(.30,.60))):
        rng,ps=interval(obj,mids)
        exact,exact_ps=interval(obj,mids,np.zeros_like(HALF))
        bounds[label]=dict(quote_bands=rng,observed_mids_exact=exact,
                           noiseless_mids_exact=interval(obj,true_quotes,np.zeros_like(HALF))[0])
        for side,witness in zip(("min","max"),exact_ps):
            witnesses[label+"_exact_mid_"+side]=witness
        for side,witness in zip(("min","max"),ps):
            name=label+"_"+side
            witnesses[name]=witness
            bounds[label][side+"_witness_quotes_bp"]=(A@witness).tolist()
    shock=mids.copy()
    # Move one tranche toward its maximum standalone feasible quote. It remains
    # individually feasible with the fixed index marginal, but challenges joint fit.
    upper=linprog(-A[-1],A_eq=E,b_eq=MEAN,method="highs")
    assert upper.success
    shock[-1]=.75*(A[-1]@upper.x)+.25*mids[-1]
    full=lp(np.zeros(N+1),shock)
    gs=base_skew(mids)
    if gs["audits"] is not None:
        eq=np.column_stack([np.zeros(len(T)),*[gaussian_equity(j["selected_rho"],440)[:,i+1]
                          for i,j in enumerate(gs["nodes"])]])
        refined=[1e4*(pp-c*ann) for c,(pp,ann) in zip(COUPONS,
                 [cashlegs(k) for k in (np.diff(eq,axis=1)/np.diff(DET)).T])]
        gs["audits"]["max_refined_pricing_error_bp"]=float(max(abs(np.array(refined)-mids)))
    output=dict(names=N,pd=PD,detachment=DET.tolist(),coupons_bp=(1e4*COUPONS).tolist(),
                quote_mid_bp=mids.tolist(),quote_halfwidth_bp=HALF.tolist(),truth_quotes_bp=true_quotes.tolist(),
                models={k:{**law_metrics(p,mids),**meta} for k,(p,meta) in models.items()},
                gaussian_base_correlation=gs,bounds=bounds,
                inconsistent_case=dict(shocked_mid_bp=shock.tolist(),feasible_at_original_bands=bool(full.success),
                                       solver_status=int(full.status),minimum_halfwidth_multiplier=minimal_band_expansion(shock)),
                quadrature_validation=dict(clayton_max_quote_delta_bp=float(np.max(abs(A@(mixture(.33,1.45,.32,24)-truth)))),
                    truth_pd_error=float(E[1]@truth-PD)))
    return output,{**{k:r[0] for k,r in models.items()},**witnesses}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,default=Path("results"))
    args=ap.parse_args()
    output,laws=run()
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"inverse_results.json").write_bytes((json.dumps(output,indent=2,allow_nan=False)+"\n").encode())
    with (args.out/"implied_laws.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(["defaults","portfolio_loss",*laws])
        writer.writerows(zip(K,L,*laws.values()))

if __name__=="__main__":
    main()
