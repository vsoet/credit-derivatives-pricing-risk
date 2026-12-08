"""Unilateral CDS buyer CVA: static bivariate copula and two disjoint settlement branches."""
from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache
import argparse,csv,json,math,platform
from pathlib import Path
import numpy as np
import scipy
from scipy.special import ndtr,ndtri,stdtr,stdtrit,roots_legendre
from scipy.optimize import brentq

T=5.
DATES=np.arange(1,21)*.25
START=DATES-.25
LGD=.60
RATE=.03
DEALER=.025
REC=.40
DAYS=260
DF=4.
RHO=(-.30,0.,.10,.20,.30,.40,.50,.60,.70,.80,.90,.95)
TENORS=(1.,3.,5.)
BASE=(.01,.015,.020)
NOTIONAL=1e6

@dataclass(frozen=True)
class Curve:
    levels:tuple[float,float,float]=BASE
    def H(self,t):
        return np.maximum(0,np.minimum(np.asarray(t)[...,None],[1.,3.,np.inf])-[0.,1.,3.])@self.levels
    def hazard(self,t):
        return np.take(self.levels,np.searchsorted([1.,3.],t,side="right"))
    def pd(self,t):
        return -np.expm1(-self.H(t))
    def density(self,t):
        return self.hazard(t)*np.exp(-self.H(t))
    def inverse(self,u):
        e=-np.log1p(-u)
        k1=self.levels[0];k3=k1+2*self.levels[1]
        return np.where(e<k1,e/k1,np.where(e<k3,1+(e-k1)/self.levels[1],3+(e-k3)/self.levels[2]))

@lru_cache(maxsize=16)
def nodes(n):
    return roots_legendre(n)
def gauss(a,b,n):
    z,w=nodes(n)
    half=(b-a)/2
    return a[...,None]+half[...,None]*(1+z),half[...,None]*w

def discount(t):
    return np.exp(-RATE*t)

def marginal_s(u):
    return np.exp(-DEALER*np.asarray(u))

def quant(p,fam):
    return ndtri(p) if fam=="gaussian" else stdtrit(DF,p)

def con_surv(z_signal,z_target,rho,fam):
    if fam=="gaussian":
        return ndtr((rho*z_signal-z_target)/math.sqrt(1-rho*rho))
    if fam!="student_t":raise ValueError("unknown copula")
    sig=np.sqrt((DF+z_signal*z_signal)*(1-rho*rho)/(DF+1))
    return stdtr(DF+1,(rho*z_signal-z_target)/sig)

def price_clean(curve,lag,n=16,maturity=T):
    target=DATES<=maturity
    a,b=START[target],DATES[target]
    u,w=gauss(a,b,n)
    w=w*discount(u+lag)*curve.density(u)
    protection=LGD*w.sum()
    accr=(w*(u-a[:,None])).sum()
    premium=(.25*discount(b)*np.exp(-curve.H(b))).sum()+accr
    return protection,premium

def conditional_legs(c,curve,rho,fam,lag,n=18):
    """Time-zero discounted future legs multiplied by P(ref alive at c | dealer=c)."""
    c=np.atleast_1d(c)
    zs=quant(-np.expm1(-DEALER*c),fam)
    # Clip past coupon periods to empty intervals.
    a=np.minimum(np.maximum(c[:,None],START),DATES)
    b=np.broadcast_to(DATES,a.shape)
    mask=b>c[:,None]
    u,w=gauss(a,b,n)
    s_u=con_surv(zs[:,None,None],quant(curve.pd(u),fam),rho,fam)
    s_a=con_surv(zs[:,None],quant(curve.pd(a),fam),rho,fam)
    s_b=con_surv(zs[:,None],quant(curve.pd(b),fam),rho,fam)
    # Integration by parts, valid for all continuous copula conditionals:
    # integral g dF = g(a)S(a) - g(b)S(b) + integral g' S du.
    dw=discount(u+lag)*w*s_u
    da=discount(a+lag); db=discount(b+lag)
    pp=da*s_a-db*s_b-RATE*dw.sum(axis=-1)
    ao=da*(a-START)*s_a-db*(b-START)*s_b+(dw*(1-RATE*(u-START[None,:,None]))).sum(axis=-1)
    protection=LGD*pp.sum(axis=1)
    premium=(ao+.25*discount(b)*s_b*mask).sum(axis=1)
    return protection,premium

class Model:
    def __init__(self,curve,rho,fam,lag,outer=32,inner=18):
        if not -1<rho<1 or lag<0 or fam not in ("gaussian","student_t"):
            raise ValueError("invalid rho, lag or copula")
        self.curve,self.rho,self.fam,self.lag=curve,rho,fam,lag
        self.prot,self.ann=price_clean(curve,lag)
        self.par=self.prot/self.ann
        # Densify near zero and break every quarter. Hazard knots 1,3 already split.
        cuts=np.r_[0.,1e-7,1e-5,.0005,.005,.025,.08,DATES]
        c,w=gauss(cuts[:-1],cuts[1:],outer)
        c,w=c.ravel(),w.ravel()
        self.wd=w*DEALER*marginal_s(c)
        self.cp,self.ca=conditional_legs(c,curve,rho,fam,lag,inner)
        self.ref_alive_first=float(self.wd@con_surv(quant(-np.expm1(-DEALER*c),fam),quant(curve.pd(c),fam),rho,fam))
        # Reference defaults first, but an unpaid protection claim still exists.
        zr=quant(curve.pd(c),fam)
        sc0=con_surv(zr,quant(-np.expm1(-DEALER*c),fam),rho,fam)
        sc1=con_surv(zr,quant(-np.expm1(-DEALER*(c+lag)),fam),rho,fam)
        mass=np.maximum(sc0-sc1,0)
        wr=w*curve.density(c)
        self.pending_mass=float(wr@mass)
        self.default_full_pay_mass=float(wr@sc1)
        self.pending_weight=wr*mass*discount(c+lag)
        self.pending_accrual=c-np.floor(c*4)*.25
        self.joint5=float((self.wd)@(1-con_surv(quant(-np.expm1(-DEALER*c),fam),quant(curve.pd(T),fam),rho,fam)))
    def cva(self,s,rec=REC):
        if not 0<=rec<=1: raise ValueError("invalid dealer recovery")
        live=(1-rec)*float(self.wd@np.maximum(self.cp-s*self.ca,0.))
        pending=(1-rec)*float(self.pending_weight@np.maximum(LGD-s*self.pending_accrual,0.))
        return live,pending
    def price(self,s,rec=REC):
        return self.prot-s*self.ann-sum(self.cva(s,rec))
    def record(self,s=None):
        at=self.par if s is None else s
        live,pending=self.cva(at)
        v=live+pending
        risky=brentq(self.price,0.,self.par+1e-12,xtol=1e-14)
        p_ref=float(self.curve.pd(T)); p_c=float(1-marginal_s(T))
        return dict(copula=self.fam,rho=self.rho,settlement_days=round(self.lag*DAYS),
             ref_pd_5y=p_ref,dealer_pd_5y=p_c,joint_pd_5y=self.joint5,
             default_indicator_corr_5y=(self.joint5-p_ref*p_c)/math.sqrt(p_ref*(1-p_ref)*p_c*(1-p_c)),
             dealer_first_live_probability=self.ref_alive_first,
             dealer_fails_during_settlement_probability=self.pending_mass,
             probability_no_full_payment_cond_ref_default=1-self.default_full_pay_mass/p_ref,
             clean_par_bp=self.par*10000,charge_coupon_bp=at*10000,
             clean_annuity=self.ann,cva_live_pv_bp=live*10000,cva_pending_pv_bp=pending*10000,
             cva_upfront_bp=v*10000,cva_usd_per_1m=v*NOTIONAL,cva_running_equiv_bp=v/self.ann*10000,
             risky_fair_running_bp=risky*10000,par_spread_reduction_bp=(self.par-risky)*10000)

def positive_leg_oracle(curve,rho,fam,lag,c,n=55):
    """Direct conditional density, rather than integration by parts; independent pricing check."""
    c=np.atleast_1d(c)
    zc=quant(-np.expm1(-DEALER*c),fam)
    a=np.minimum(np.maximum(c[:,None],START),DATES)
    b=np.broadcast_to(DATES,a.shape)
    u,w=gauss(a,b,n)
    zu=quant(curve.pd(u),fam)
    if fam!="gaussian":raise ValueError("oracle is Gaussian")
    sd=math.sqrt(1-rho*rho)
    x=(zu-rho*zc[:,None,None])/sd
    lam=curve.density(u)*np.exp(.5*(zu**2-x**2))/sd
    protection=LGD*(discount(u+lag)*w*lam).sum(axis=(1,2))
    arv=(discount(u+lag)*w*lam*(u-START[None,:,None])).sum(axis=(1,2))
    scheduled=(.25*discount(b)*con_surv(zc[:,None],quant(curve.pd(b),fam),rho,fam)*(b>c[:,None])).sum(axis=1)
    return protection,arv+scheduled

def mc_check(rho,model,n=2_000_000,seed=927114):
    """Direct event order with Gaussian copula; CVA via discounted lost claims."""
    rng=np.random.default_rng(seed)
    zc=rng.normal(size=n)
    zr=rho*zc+math.sqrt(1-rho*rho)*rng.normal(size=n)
    tc=-np.log1p(-ndtr(zc))/DEALER
    tr=model.curve.inverse(ndtr(zr))
    valid=(tc<tr)&(tc<T)
    pending=(tr<tc)&(tr<=T)&(tc<=tr+model.lag)
    vt=np.zeros(n)
    st=np.zeros(n)
    s=model.par
    c=tc[valid]
    # Recompute directly on a dense grid within each quarter, no interpolation across coupon jumps.
    handle=np.floor(c*4).astype(int)
    for q in range(20):
        select=handle==q
        if not np.any(select):continue
        a=q/4.; b=(q+1)/4.
        grid=np.linspace(a+1e-10,b-1e-10,241)
        pa,an=positive_leg_oracle(model.curve,rho,"gaussian",model.lag,grid)
        # At VERY early times use the main form for the single first interpolation cell.
        mass=con_surv(quant(-np.expm1(-DEALER*grid),"gaussian"),quant(model.curve.pd(grid),"gaussian"),rho,"gaussian")
        marks=np.divide(pa-s*an,mass,out=np.zeros_like(pa),where=mass>0)
        pred=np.interp(c[select],grid,marks)
        early=c[select]<grid[1] if q==0 else np.zeros(select.sum(),bool)
        if early.any():
            ce=c[select][early]
            xp,xa=conditional_legs(ce,model.curve,rho,"gaussian",model.lag,24)
            xe=con_surv(quant(-np.expm1(-DEALER*ce),"gaussian"),quant(model.curve.pd(ce),"gaussian"),rho,"gaussian")
            pred[early]=(xp-s*xa)/xe
        st[valid.nonzero()[0][select]]=(1-REC)*np.maximum(pred,0)
    r=tr[pending]
    vt[pending]=(1-REC)*discount(r+model.lag)*np.maximum(LGD-s*(r-np.floor(r*4)*.25),0)
    v=st+vt
    return dict(n=n,seed=seed,rho=rho,cva_bp=float(v.mean()*1e4),se_bp=float(v.std(ddof=1)/np.sqrt(n)*1e4),
                live_bp=float(st.mean()*1e4),pending_bp=float(vt.mean()*1e4),
                live_count=int(valid.sum()),pending_count=int(pending.sum()))

def wider_curve(base):
    spreads=[np.divide(*price_clean(base,0,maturity=t))+.01 for t in TENORS]
    lev=[]
    for t,s in zip(TENORS,spreads):
        def objective(a):
            levels=(lev+[a]+[a]*3)[:3]
            p,an=price_clean(Curve(tuple(levels)),0,maturity=t)
            return p-s*an
        lev.append(brentq(objective,0.,2.,xtol=3e-14))
    return Curve(tuple(lev)),spreads

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    base=Curve()
    rows=[]; mc={}; convergence=[]
    for fam in ("gaussian","student_t"):
        for lag_d in (0,10,30):
            for rho in RHO:
                lag=lag_d/DAYS
                # Refined deterministic price; no sampling in the headline numbers.
                m=Model(base,rho,fam,lag,outer=96,inner=24)
                r=m.record()
                coarse=Model(base,rho,fam,lag,outer=48,inner=16).record()
                r["refinement_delta_upfront_bp"]=r["cva_upfront_bp"]-coarse["cva_upfront_bp"]
                convergence.append(abs(r["refinement_delta_upfront_bp"]))
                rows.append(r)
                if fam=="gaussian" and lag_d==10 and rho in (0.,.7,.95):
                    mc[str(rho)]=mc_check(rho,m)
    # Reprice wider reference curve while holding the original fixed coupon.
    wide,quotes=wider_curve(base)
    legacy=Model(base,0.,"gaussian",10/DAYS).par
    widening=[Model(wide,rho,"gaussian",10/DAYS,96,24).record(s=legacy) for rho in (0.,.2,.7,.95)]
    output=dict(scope="Fictional uncollateralized protection buyer, unilateral dealer default and explicit cash settlement lag",
                parameters=dict(baseline_reference_hazards=BASE,reference_hazard_knots=TENORS,
                                dealer_flat_hazard=DEALER,discount_rate=RATE,reference_recovery=1-LGD,
                                dealer_recovery=REC,student_t_df=DF,days_per_year=DAYS),
                wide_reference_quotes_bp=np.asarray(quotes)*1e4,wide_reference_hazards=wide.levels,
                wide_reference_at_unchanged_coupon=widening,scenarios=rows,monte_carlo_checks=mc,
                max_refinement_delta_upfront_bp=max(convergence),
                python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__)
    (out/"summary.json").write_text(json.dumps(output,indent=2,default=lambda x:x.tolist(),allow_nan=False)+"\n",encoding="utf-8")
    with (out/"rho_sweep.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rows)
    print("scenarios",len(rows),"refinement",max(convergence),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    run(p.parse_args().out)

