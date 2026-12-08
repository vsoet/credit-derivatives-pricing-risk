"""Ten-name synthetic FtD and tranche pricing, conditional recursion and MC."""
from __future__ import annotations
import argparse, csv, json, math, platform, hashlib
from pathlib import Path
from functools import lru_cache
from itertools import product
import numpy as np
import scipy
from scipy.special import ndtr, ndtri, stdtr, stdtrit, roots_hermitenorm, roots_legendre
from scipy.stats import chi2
from scipy.optimize import brentq
from cds import StepCurve, bootstrap, cds_legs, quarterly

R=.4
LGD=1-R
RATE=.03
TENORS=(1.,3.,5.)
COUPONS=np.arange(1,21)/4
NAME_INDEX=4
NOTIONAL=1e6
DOF=4.
PRODUCTS=("first_to_default","equity_0_15","mezz_15_30","senior_30_60")
NAMES=("Aster","Birch","Cedar","Dahlia","Elm","Fir","Ginkgo","Hazel","Iris","Juniper")
QUOTES_BP=np.array([[48.,64.,79.],[60.,78.,95.],[70.,89.,108.],[79.,101.,120.],[91.,112.,137.],
                    [101.,128.,155.],[114.,145.,173.],[128.,162.,192.],[145.,181.,216.],[169.,208.,249.]])
DISC=StepCurve((5.,),(RATE,))
COUNT=np.arange(11)
LOSS=.06*COUNT
LOSS_ON_COUNT=np.array([(COUNT>0).astype(float)]+
                       [np.clip((LOSS-a)/(d-a),0,1) for a,d in ((0,.15),(.15,.30),(.30,.60))])
PAYOUT=np.array([LGD,1.,1.,1.])

def curves(quotes=QUOTES_BP):
    if np.shape(quotes)!=(10,3): raise ValueError("expected 10-by-3 quote panel")
    return tuple(bootstrap(TENORS,row/1e4,DISC,R) for row in quotes)

def pd_at(t,h):
    t=np.asarray(t,float)
    dt=np.maximum(0.,np.minimum(t[...,None],np.array(TENORS))-[0,1,3])
    return -np.expm1(-dt@h.T)

def recursion(p):
    """Conditional Poisson-binomial count law; exact recursion on 6%-loss grid."""
    n=p.shape[-1]
    q=np.zeros(p.shape[:-1]+(n+1,))
    q[...,0]=1.
    for i in range(n):
        z=p[...,i,None]
        q[...,1:i+2]=q[...,1:i+2]*(1-z)+q[...,:i+1]*z
        q[...,0]*=1-z[...,0]
    return q

@lru_cache(maxsize=16)
def quadrature(family,nf,ns):
    z,w=roots_hermitenorm(nf)
    w=w/math.sqrt(2*math.pi)
    if family=="gaussian":
        return z,w,np.ones(1),np.ones(1)
    if family!="student_t":raise ValueError("unknown copula")
    v,r=roots_legendre(ns)
    # Integrate directly over s=sqrt(chi^2_nu/nu). The smooth density
    # avoids the inverse-CDF derivative singularities at probability endpoints.
    # The missing upper-tail mass beyond 5 is < 1e-20 for the fixed nu=4.
    edges=[0,.125,.25,.5,.85,1.15,1.6,2.25,3.2,5.]
    half=np.diff(edges)/2
    scale=(np.asarray(edges[:-1])[:,None]+half[:,None]*(1+v)).ravel()
    density=2*(DOF/2)**(DOF/2)/math.gamma(DOF/2)*scale**(DOF-1)*np.exp(-DOF*scale**2/2)
    return z,w,scale,(half[:,None]*r).ravel()*density

def distribution(p,family,rho,nf=48,ns=8):
    if not 0<=rho<1:raise ValueError("rho must be in [0,1)")
    z,w,scale,sw=quadrature(family,nf,ns)
    thresh=ndtri(p) if family=="gaussian" else stdtrit(DOF,p)
    out=[]
    for block in np.array_split(thresh,max(1,math.ceil(len(thresh)/8))):
        pc=ndtr((block[:,None,None,:]*scale[None,:,None,None]-math.sqrt(rho)*z[None,None,:,None])/math.sqrt(1-rho))
        q=recursion(pc)
        out.append(np.einsum("nszk,s,z->nk",q,sw,w,optimize=True))
    return np.concatenate(out,axis=0)

def legs_from_expected(etl,times):
    etl=np.asarray(etl)
    dt=times[1]-times[0]
    mids=times-dt/2
    accr=mids-np.floor(mids*4)/4
    pp=np.r_[np.zeros((1,etl.shape[1])),etl]
    losses=np.diff(pp,axis=0)
    idx=np.rint(COUPONS/dt).astype(int)-1
    base=(.25*np.exp(-RATE*COUPONS))@(1-etl[idx])
    defaulted=np.exp(-RATE*mids)@losses
    accumulated=(np.exp(-RATE*mids)*accr)@losses
    return defaulted*PAYOUT,base+accumulated

def semi(family,rho,h,steps=12,nf=48,ns=8):
    times=np.arange(1,20*steps+1)/(4*steps)
    p=pd_at(times,h)
    counts=distribution(p,family,rho,nf,ns)
    etl=counts@LOSS_ON_COUNT.T
    dl,pl=legs_from_expected(etl,times)
    return dict(spread_bp=dl/pl*1e4,protection=dl,annuity=pl,pmf=counts[-1],
                max_count_mean_error=float(np.max(abs(counts@COUNT-p.sum(axis=1)))),
                max_pmf_mass_error=float(np.max(abs(counts.sum(axis=1)-1))),
                etl=etl,times=times, counts=counts)

def copula_uniform(n,family,rho,seed):
    rng=np.random.default_rng(seed)
    z=rng.standard_normal((n,1)); e=rng.standard_normal((n,10))
    x=math.sqrt(rho)*z+math.sqrt(1-rho)*e
    return ndtr(x) if family=="gaussian" else stdtr(DOF,x/np.sqrt(rng.chisquare(DOF,(n,1))/DOF))

def default_times(u,h):
    ex=-np.log1p(-u)
    cumulative=np.cumsum(h*np.array([1.,2.,2.]),axis=1)
    times=np.full(u.shape,np.inf)
    for j,st in reversed(list(enumerate((0.,1.,3.)))):
        c=cumulative[:,j-1] if j else 0.
        exists=(ex<=cumulative[:,j])&(h[:,j]>0)
        slope=np.where(h[:,j]>0,h[:,j],1.)
        times=np.where(exists,st+(ex-c)/slope,times)
    return times

def mc(family,rho,h,n,seed):
    u=copula_uniform(n,family,rho,seed)
    tau=np.sort(default_times(u,h),axis=1)
    live=np.isfinite(tau)
    td=np.minimum(tau,5.)
    ds=np.exp(-RATE*td)*live
    # Ordered defaults carry count decrement, not identity-dependent recovery.
    increments=np.diff(LOSS_ON_COUNT,axis=1).T
    dl=(ds@increments)*PAYOUT
    accr=td-np.floor(td*4)/4
    pl=(ds*accr)@increments
    for t in COUPONS:
        loss=LOSS_ON_COUNT[:,(tau<=t).sum(axis=1)].T
        pl+=.25*np.exp(-RATE*t)*(1-loss)
    mean=dl.mean(axis=0)/pl.mean(axis=0)
    influence=(dl-pl*mean)/pl.mean(axis=0)*1e4
    standard=influence.std(axis=0,ddof=1)/np.sqrt(n)
    return dict(spread_bp=mean*1e4,se_bp=standard,ci95_lower_bp=mean*1e4-1.96*standard,
                ci95_upper_bp=mean*1e4+1.96*standard,defaults_5y_pmf=np.bincount(live.sum(axis=1),minlength=11)/n,
                max_marginal_error=float(np.max(abs((u<=pd_at(5,h)).mean(axis=0)-pd_at(5,h)))) )

def hedge(family,h,base,stress,steps,nf,ns):
    def bump(delta):
        q=QUOTES_BP.copy()
        q[NAME_INDEX]+=delta
        c=curves(q)
        h2=np.array([a.levels for a in c])
        b=semi(family,.2,h2,steps,nf,ns)
        # Protection seller has positive premium minus loss; the hedge buys single-name protection.
        v=b["annuity"]*base["spread_bp"]/1e4-b["protection"]
        sn=cds_legs(quarterly(5.),DISC,c[NAME_INDEX]).buyer_pv(QUOTES_BP[NAME_INDEX,2]/1e4,R)
        return v,sn
    up,su=bump(1.)
    dn,sd=bump(-1.)
    central=(up-dn)*NOTIONAL/2
    scs01=(su-sd)/2
    hedge_notional=-central/scs01
    baseline_resid_up=NOTIONAL*up+hedge_notional*su
    correlation_mtm=NOTIONAL*(stress["annuity"]*base["spread_bp"]/1e4-stress["protection"])
    c=curves()
    cvalue=cds_legs(quarterly(5.),DISC,c[NAME_INDEX]).buyer_pv(QUOTES_BP[NAME_INDEX,2]/1e4,R)
    # Exactly same single-name quotes, discounting and recovery in both scenarios.
    cds_contribution=hedge_notional*(cvalue-cvalue)
    return dict(target=NAMES[NAME_INDEX],central_seller_cs01_usd=central,cds_buyer_cs01_per_1m_usd=scs01*NOTIONAL,
                signed_cds_protection_bought_usd=hedge_notional,cs01_residual_usd=central+hedge_notional*scs01,
                bump_plus_one_residual_usd=baseline_resid_up,unhedged_rho_shock_usd=correlation_mtm,
                cds_rho_shock_usd=cds_contribution,hedged_rho_shock_usd=correlation_mtm+cds_contribution)

def implied(h,target):
    # Gaussian compound-correlation inversion at 5y, not a multi-tranche calibration.
    grid=np.r_[np.linspace(0,.92,24),.94,.95]
    @lru_cache(maxsize=100)
    def spreads(r):
        return semi("gaussian",r,h,6,72,1)["spread_bp"]
    vv=np.stack([spreads(float(r)) for r in grid])
    results=[]
    for j in range(4):
        dif=vv[:,j]-target[j]
        roots=[]
        for i in range(len(grid)-1):
            if dif[i]==0:
                roots.append(float(grid[i]))
            elif dif[i]*dif[i+1]<0:
                roots.append(brentq(lambda r: spreads(r)[j]-target[j],grid[i],grid[i+1],xtol=5e-8))
        if dif[-1]==0:roots.append(float(grid[-1]))
        results.append(dict(roots=roots,sampled_min_bp=float(vv[:,j].min()),sampled_max_bp=float(vv[:,j].max())))
    return results

def jsonify(obj):
    if isinstance(obj,np.ndarray): return obj.tolist()
    if isinstance(obj,np.generic): return obj.item()
    raise TypeError(type(obj))

def export(out,n):
    out.mkdir(parents=True,exist_ok=False)
    c=curves()
    h=np.array([x.levels for x in c])
    error=max(abs(cds_legs(quarterly(t),DISC,curve).par_spread(R)*1e4-q)
              for row,curve in zip(QUOTES_BP,c) for t,q in zip(TENORS,row))
    big={}
    records=[]
    for fam,r in product(("gaussian","student_t"),(.2,.7)):
        main=semi(fam,r,h,12,48,8)
        refine=semi(fam,r,h,24,64,12)
        sim=mc(fam,r,h,n,828391)
        pmf=refine["pmf"]
        outrec={k:refine[k] for k in ("spread_bp","protection","annuity","pmf","max_count_mean_error","max_pmf_mass_error")}
        outrec.update(coarse_minus_refined_bp=main["spread_bp"]-refine["spread_bp"],
                      monte_carlo=sim,p_at_least_one=1-pmf[0],p_at_least_six=pmf[6:].sum(),
                      expected_default_count=pmf@COUNT,kendall_tau=2*math.asin(r)/math.pi,
                      copula_lower_tail=0. if fam=="gaussian" else float(2*stdtr(DOF+1,-math.sqrt((DOF+1)*(1-r)/(1+r)))))
        big[f"{fam}_{r}"]=outrec
        for j,prod in enumerate(PRODUCTS):
            records.append([fam,r,prod,refine["spread_bp"][j],sim["spread_bp"][j],sim["se_bp"][j],
                            sim["ci95_lower_bp"][j],sim["ci95_upper_bp"][j],main["spread_bp"][j]-refine["spread_bp"][j]])
        with (out/f"{fam}_{r}_curves.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f)
            w.writerow(["year",*PRODUCTS,*[f"count_{i}_probability" for i in COUNT]])
            w.writerows(np.c_[refine["times"],refine["etl"],refine["counts"]])
        print(fam,r,refine["spread_bp"],flush=True)
    risk={f:hedge(f,h,big[f"{f}_0.2"],big[f"{f}_0.7"],24,64,12) for f in ("gaussian","student_t")}
    skew={str(r):implied(h,big[f"student_t_{r}"]["spread_bp"]) for r in (.2,.7)}
    with (out/"comparisons.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(["family","rho","contract","recursive_bp","mc_bp","mc_se_bp","mc_ci_low","mc_ci_high","coarse_minus_refined_bp"])
        w.writerows(records)
    result=dict(numpy=np.__version__,scipy=scipy.__version__,python=platform.python_version(),
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),n_paths=n,seed=828391,
                names=NAMES,tenors=TENORS,quotes_bp=QUOTES_BP,hazards=h,pd_5y=pd_at(5,h),
                contracts=PRODUCTS,recovery=R,df_student=DOF,disc_rate=RATE,
                max_bootstrap_error_bp=error,scenarios=big,hedges=risk,gaussian_compound_matches_to_t=skew)
    (out/"summary.json").write_text(json.dumps(result,indent=2,default=jsonify,allow_nan=False)+"\n",encoding="utf-8")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--paths",type=int,default=250000)
    args=p.parse_args()
    if args.paths<2: p.error("paths must be >= 2")
    export(args.out,args.paths)
if __name__=="__main__":main()

