"""Paired synthetic CIR credit / Gaussian short-rate hedge replay; no live inputs."""
from __future__ import annotations
import argparse, csv, json, math, platform, unittest
from pathlib import Path
from functools import lru_cache
import numpy as np

DAYS=260
Q=65
T=5.
N=1e6
LEGACY=1008239.3595798471
CLN=.03968839150186111
CDS=.009497309205246994
R=.40
K,TH,SIG=.45,.020,.11
A,SR,F=.12,.010,.03
HALF_CDS,HALF_IRS=.0002,.00004
NODES,WEIGHTS=np.polynomial.legendre.leggauss(10)

def cir(u):
    g=math.sqrt(K*K+2*SIG*SIG)
    z=np.exp(-g*u)
    d=(g+K)*(1-z)+2*g*z
    b=2*(1-z)/d
    bp=1-K*b-.5*SIG**2*b*b
    la=2*K*TH/SIG**2*(np.log(2*g/d)+(K-g)*u/2)
    return la,b,bp

def intvar(u):
    return (SR/A)**2*(u+2*np.expm1(-A*u)/A-np.expm1(-2*A*u)/(2*A))

def df(t,u,x,flat=F):
    b=-np.expm1(-A*u)/A
    return np.exp(-flat*u-b*x+.5*(intvar(t)+intvar(u)-intvar(t+u)))

def alpha(t):
    return F+.5*(SR/A)**2*(-np.expm1(-A*t))**2

@lru_cache(maxsize=1800)
def grid(t):
    ticks=np.arange(1,21)*Q
    due=ticks[ticks>t*DAYS+1e-8]/DAYS
    start=np.r_[t,due[:-1]]
    half=(due-start)/2
    tu=(start[:,None]+half[:,None]*(1+NODES)).ravel()
    w=(half[:,None]*WEIGHTS).ravel()
    acc=(tu-np.repeat(due-.25,len(NODES)))
    return due-t,tu-t,w,acc

def marks(t,l,x,growth,irs_k,flat=F):
    """Dirty mid PV per $1; current credit and discount factors are independent."""
    l=np.asarray(l)[...,None]
    x=np.asarray(x)[...,None]
    pay,u,w,acc=grid(float(t))
    la,b,bp=cir(u)
    dens=np.exp(la-l*b)*(K*TH*b+l*bp)
    weighted=df(t,u,x,flat)*dens*w
    integ=weighted.sum(axis=-1)
    la,b,_=cir(pay)
    risky=df(t,pay,x,flat)*np.exp(la-l*b)
    prem=.25*risky.sum(axis=-1)+(weighted*acc).sum(axis=-1)
    note=CLN*.25*risky.sum(axis=-1)+risky[...,-1]+R*integ
    protection=(1-R)*integ
    cds=protection-CDS*prem
    d=df(t,pay,x,flat)
    swap_a=.25*d.sum(axis=-1)
    swap=np.asarray(growth)-d[...,-1]-irs_k*swap_a
    return np.stack([note,cds,swap,prem,swap_a,protection/prem],axis=-1)

def targets(t,l,x,g,k,known=None):
    eps=1e-5
    ll=np.maximum(0,l-eps)
    up=marks(t,l+eps,x,g,k)
    dn=marks(t,ll,x,g,k)
    dh=(up[...,:2]-dn[...,:2])/(l+eps-ll)[...,None]
    nr=marks(t,l,x+eps,g,k)
    sr=marks(t,l,x-eps,g,k)
    dx=(nr[...,:3]-sr[...,:3])/(2*eps)
    ns=-N*dh[...,0]/dh[...,1]
    ni=-(N*dx[...,0]+ns*dx[...,1])/dx[...,2]
    return ns,ni,dh,dx,(up[...,5]-dn[...,5])/(l+eps-ll)

def initial():
    lo,hi=0.,.12
    if not marks(0.,lo,0.,1.,0.)[5]<CDS<marks(0.,hi,0.,1.,0.)[5]:
        raise ValueError("Initial five-year CDS par-spread calibration is not bracketed")
    for _ in range(55):
        m=(lo+hi)/2
        if marks(0.,m,0.,1.,0.)[5]>CDS: hi=m
        else: lo=m
    l0=(lo+hi)/2
    rate=(1-np.exp(-F*T))/(.25*np.exp(-F*np.arange(1,21)/4).sum())
    n,s,dh,dx,ds=targets(0.,np.array(l0),np.array(0.),1.,rate)
    v0=marks(0.,l0,0.,1.,rate)
    vf=marks(0.,l0,0.,1.,rate,flat=F+.01)
    w=np.array([[N,LEGACY,0.],[N,n,0.],[N,n,s]])
    return l0,rate,float(n),float(s),dict(
        model_initial_hazard=l0,irs_fixed_rate=rate,legacy_cds_usd=LEGACY,
        matched_cds_usd=float(n),payer_irs_usd=float(s),initial_mark_per_usd=v0.tolist(),
        initial_cs01_usd=((w[:,:2]@dh)/ds*1e-4).tolist(),
        initial_rate_dv01_usd=(w@dx*1e-4).tolist(),
        parallel_plus_100bp_usd=(w@(vf[:3]-v0[:3])).tolist())

def state_paths(n,steps,seed,l0):
    rng=np.random.default_rng(seed)
    z=np.empty((steps+1,n)); x=np.empty_like(z); b=np.empty_like(z)
    z[0],x[0],b[0]=l0,0.,1.
    dt=1/DAYS; er=math.exp(-A*dt)
    s=SIG**2*(-math.expm1(-K*dt))/(4*K)
    decay=math.exp(-K*dt)
    for i in range(1,steps+1):
        z[i]=s*rng.noncentral_chisquare(4*K*TH/SIG**2,z[i-1]*decay/s)
        x[i]=er*x[i-1]+SR*math.sqrt(-math.expm1(-2*A*dt)/(2*A))*rng.standard_normal(n)
        ra=alpha((i-1)*dt)+x[i-1]
        rb=alpha(i*dt)+x[i]
        b[i]=b[i-1]*np.exp(.5*(ra+rb)*dt)
    e=rng.exponential(size=n)
    mass=.5*(z[1:]+z[:-1])*dt
    cm=np.cumsum(mass,axis=0)
    caught=cm>=e
    idx=np.where(caught.any(axis=0),caught.argmax(axis=0)+1,steps+1)
    frac=np.zeros(n)
    hit=idx<=steps
    col=np.where(hit)[0]; ii=idx[col]
    # Crossing under linear within-step hazard: a*f + .5*d*f^2 = e_left/dt.
    h0=z[ii-1,col]; d=z[ii,col]-h0
    left=(e[col]-(cm[ii-1,col]-mass[ii-1,col]))/dt
    frac[col]=2*left/(h0+np.sqrt(np.maximum(0,h0*h0+2*d*left)))
    return z,x,b,idx,frac

NAMES=["legacy_static_cds","matched_static_cds","matched_static_cds_irs","weekly_cds_irs"]

def verify_policy_metrics(net,fees,gap,cb,ib,last):
    loss=-net
    k=max(1,int(math.ceil(.05*len(net))))
    return dict(mean_pnl_usd=float(net.mean()),variance_usd2=float(net.var(ddof=1)),sd_usd=float(net.std(ddof=1)),
                es95_loss_usd=float(np.sort(loss)[-k:].mean()),mean_slippage_usd=float(fees.mean()),
                mean_cds_turnover_usd=float(cb.mean()),mean_irs_turnover_usd=float(ib.mean()),
                median_abs_default_gap_usd=float(np.median(abs(gap))) if len(gap) else None,
                p95_abs_default_gap_usd=float(np.quantile(abs(gap),.95)) if len(gap) else None,
                mean_default_gap_usd=float(gap.mean()) if len(gap) else None,
                worst_default_gap_usd=float(gap.min()) if len(gap) else None,
                mean_last_fill_age_days=float(last.mean()) if len(last) else None)

def simulate(seed,n,steps,force=False):
    l0,k,nc,ni,init=initial()
    l,x,b,idx,f=state_paths(n,steps,seed,l0)
    if force:
        # Same definition for every policy. This is an unweighted stress cohort.
        rng=np.random.default_rng(seed+923)
        idx=rng.integers(2,steps+1,size=n)
        f=rng.uniform(.01,.99,n)
    col=np.arange(n)
    h=np.repeat(np.array([[LEGACY,nc,nc,nc],[0.,0.,ni,ni]])[:,None,:],n,axis=1)
    mark=marks(0.,l0,0.,1.,k)
    fee=np.abs(h[0])*HALF_CDS*mark[3]+np.abs(h[1])*HALF_IRS*mark[4]
    turn=np.abs(h.copy())
    cash=-N*mark[0]-h[0]*mark[1]-h[1]*mark[2]
    last=np.zeros((n,4))
    pending=None
    gap=np.full((n,4),np.nan)
    gap_basis=gap.copy()
    ages=gap.copy()
    for i in range(1,steps+1):
        t=i/DAYS
        prev=(i-1)//Q*Q
        gr=b[i]/b[prev]
        hit=np.flatnonzero(idx==i)
        alive=idx>i
        m=marks(t,l[i],x[i],1. if i%Q==0 else gr,k)
        if len(hit):
            frac=f[hit]
            tau=(i-1+frac)/DAYS
            accr=(i-1+frac-prev)/DAYS
            # Left-limit marks at estimated default times. Rates and hazard interpolate.
            ll=l[i-1,hit]+frac*(l[i,hit]-l[i-1,hit])
            xx=x[i-1,hit]+frac*(x[i,hit]-x[i-1,hit])
            ra=alpha((i-1)/DAYS)+x[i-1,hit]
            rb=alpha(t)+x[i,hit]
            bt=b[i-1,hit]*np.exp((ra*frac+.5*(rb-ra)*frac**2)/DAYS)
            gg=bt/b[prev,hit]
            pre=np.array([marks(tt,lh,rx,g,k) for tt,lh,rx,g in zip(tau,ll,xx,gg)])
            credit=(1-R)-CDS*accr
            payout=R*N+h[0,hit]*credit[:,None]
            gap[hit]=payout-N*pre[:,0,None]-h[0,hit]*pre[:,1,None]
            # Immediate settlement stress only: recovery on the note is 15 points lower.
            gap_basis[hit]=gap[hit]-.15*N
            ages[hit]=(i-1+frac)[:,None]-last[hit]
            cash[hit]+=payout/bt[:,None]
            h[0,hit]=0
        if i%Q==0:
            cash[alive]+=(N*CLN-h[0,alive]*CDS)*.25/b[i,alive,None]
            cash+=h[1]*(gr-1.-k*.25)[:,None]/b[i,:,None]
        if len(hit):
            # IRS remains live through the default interval and is unwound at its close.
            cash[hit]+=h[1,hit]*m[hit,2,None]/b[i,hit,None]
            fee[hit]+=np.abs(h[1,hit])*HALF_IRS*m[hit,4,None]/b[i,hit,None]
            turn[1,hit]+=abs(h[1,hit])
            h[1,hit]=0
        if pending is not None:
            d0=pending[0][alive]-h[0,alive,3]
            d1=pending[1][alive]-h[1,alive,3]
            cash[alive,3]-=(d0*m[alive,1]+d1*m[alive,2])/b[i,alive]
            fee[alive,3]+=(abs(d0)*HALF_CDS*m[alive,3]+abs(d1)*HALF_IRS*m[alive,4])/b[i,alive]
            turn[0,alive,3]+=abs(d0); turn[1,alive,3]+=abs(d1)
            h[0,alive,3]+=d0; h[1,alive,3]+=d1
            trading=alive.copy()
            trading[alive]=(abs(d0)+abs(d1)>1e-8)
            last[trading,3]=i
            pending=None
        if i%5==0 and i+1<steps:
            pending=targets(t,l[i],x[i],1. if i%Q==0 else gr,k)[:2]
        if i==steps:
            cash[alive]+=(N*m[alive,0,None]+h[0,alive]*m[alive,1,None]+h[1,alive]*m[alive,2,None])/b[i,alive,None]
            fee[alive]+=(abs(h[0,alive])*HALF_CDS*m[alive,3,None]+abs(h[1,alive])*HALF_IRS*m[alive,4,None])/b[i,alive,None]
            turn[:,alive]+=abs(h[:,alive])
    hit=idx<=steps
    out={}
    for j,name in enumerate(NAMES):
        out[name]={str(s):verify_policy_metrics(cash[:,j]-s*fee[:,j],s*fee[:,j],gap[hit,j],turn[0,:,j],turn[1,:,j],ages[hit,j])
                   for s in (0,1,2)}
        out[name]["basis_stress_p95_abs_gap_usd"]=float(np.quantile(abs(gap_basis[hit,j]),.95)) if hit.any() else None
    net=cash-fee
    return dict(seed=seed,n=n,days=steps,defaults=int(hit.sum()),forced=force,initial=init,policies=out), (net,cash,fee,gap,ages,idx,f)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--n",type=int,default=1000)
    a=p.parse_args()
    if a.n<2: p.error("n must be >=2")
    a.out.mkdir(parents=True,exist_ok=False)
    payload=dict(python=platform.python_version(),numpy=np.__version__,inputs=dict(
        CIR=dict(kappa=K,theta=TH,sigma=SIG),HW=dict(a=A,sigma=SR,flat=F),
        issue_coupon=CLN,cds_coupon=CDS,recovery=R,CDS_half_bidask_bp=HALF_CDS*1e4,IRS_half_bidask_bp=HALF_IRS*1e4))
    datasets=[("main",240281,False),("replicate",840123,False),("forced_gap",271909,True)]
    rng=np.random.default_rng(67411)
    for label,seed,forced in datasets:
        d, arrays=simulate(seed,a.n,2*DAYS,forced)
        net,gross,fee,gap,ages,idx,f=arrays
        if not forced:
            samp=rng.integers(0,a.n,size=(2000,a.n))
            b=net[samp,2].std(axis=1,ddof=1)
            w=net[samp,3].std(axis=1,ddof=1)
            d["paired_bootstrap_weekly_minus_matched_static_sd_ci_usd"]=np.quantile(w-b,[.025,.975]).tolist()
        payload[label]=d
        with (a.out/f"{label}_paths.csv").open("w",newline="",encoding="utf-8") as g:
            wr=csv.writer(g)
            wr.writerow(["path","policy","default_time_year","net_pv_pnl_usd","gross_pv_pnl_usd","pv_slippage_usd","default_gap_usd","last_fill_age_business_days"])
            for i in range(a.n):
                for j,name in enumerate(NAMES):
                    default=np.isfinite(gap[i,j])
                    wr.writerow([i,name,(idx[i]-1+f[i])/DAYS if default else "",net[i,j],gross[i,j],fee[i,j],
                                gap[i,j] if default else "",ages[i,j] if default else ""])
        print(label,d["defaults"],flush=True)
    (a.out/"summary.json").write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
if __name__=="__main__":
    main()

