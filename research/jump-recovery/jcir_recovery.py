"""Jump-CIR, exact Beta marginal recovery under Q, and recovery-lock hedge replay."""
from __future__ import annotations
import argparse, csv, json, math, platform
from functools import lru_cache
from pathlib import Path
import numpy as np
import scipy
from scipy.optimize import brentq
import cir_hedge as old

K,SIG,TH=old.K,old.SIG,old.TH
DAYS,Q,T,N=old.DAYS,old.Q,old.T,old.N
EXPO, JUMP_MEAN=.25,.02
RB=45.
R0=.4
RV=.04
REC_HALF=.01
LEGACY_GAP=167633.6851265264
NODES, WEIGHTS=np.polynomial.legendre.leggauss(20)
NAMES=("static_fixed_payout","weekly_fixed_payout","weekly_with_recovery_swap",
       "weekly_recovery_swap_basis","weekly_vanilla_auction_cds")
CDS_IDX=np.array([1,1,1,1,4])
SWAP_HOLD=N*np.array([0,0,1,1,0])

def bpair(u,b):
    g=math.sqrt(K*K+2*SIG**2)
    rp=2/(K+g);rm=-(K+g)/SIG**2
    e=np.exp(-g*u);q=(b-rp)/(b-rm)*e
    return (rp-q*rm)/(1-q),e*((rp-rm)/(b-rm)/(1-q))**2

def coeff(u,b,xi,eta):
    u=np.asarray(u,float)
    theta=TH-xi*eta/K
    if theta<=0:raise ValueError("mean-preserving diffusion drift must stay positive")
    B,db=bpair(u,b)
    u2=u[...,None]*(1+NODES)/2
    bt,dt=bpair(u2,b)
    w=u[...,None]*WEIGHTS/2
    A=-(w*(K*theta*bt+xi*eta*bt/(1+eta*bt))).sum(axis=-1)
    da=-(w*(K*theta+xi*eta/(1+eta*bt)**2)*dt).sum(axis=-1)
    return A,B,da,db

def surv(co,l):
    a,b,_,_=co
    return np.exp(a-l*b)

def dens(co,l):
    a,b,da,db=co
    return np.exp(a-l*b)*(l*db-da)

def recovery_cdf(r,g):
    # Beta(2,3) CDF plus g multiplied by first partial centered moment.
    f=6*r**2-8*r**3+3*r**4
    rpart=4*r**3-6*r**4+2.4*r**5
    return f+g*(rpart-R0*f)

def recovery(u,l,m,gamma):
    lo=np.zeros_like(u);hi=np.ones_like(u)
    g=gamma*(np.exp(-RB*l)-m)
    for _ in range(38):
        r=(lo+hi)/2
        below=recovery_cdf(r,g)<u
        lo=np.where(below,r,lo);hi=np.where(below,hi,r)
    return (lo+hi)/2

@lru_cache(maxsize=3500)
def features(t,xi,eta):
    pay,u,w,accr=old.grid(t)
    return pay,u,w,accr,coeff(pay,0,xi,eta),coeff(u,0,xi,eta),coeff(u,RB,xi,eta)

def initial(xi):
    eta=JUMP_MEAN
    pay,u,w,accr,g0,f0,fb=features(0.,xi,eta)
    df=old.df(0,u,0)
    def calc(h):
        f=dens(f0,h)
        d=(df*w*f).sum()
        a=(.25*old.df(0,pay,0)*surv(g0,h)).sum()+(df*w*f*accr).sum()
        return d,a
    def par_err(h):
        d,a=calc(h);return (1-R0)*d-old.CDS*a
    l0=brentq(par_err,0,.15,xtol=1e-14)
    prob=1-surv(coeff(T,0,xi,eta),l0)
    m=float(np.dot(w,dens(fb,l0))/prob)
    gamma=.95/max(m*(1-R0),(1-m)*R0)
    db,ann=calc(l0)
    mdisc=float(np.dot(w*df,dens(fb,l0))/db)
    strike=R0+gamma*RV*(mdisc-m)
    ir=(1-np.exp(-old.F*T))/(.25*np.exp(-old.F*np.arange(1,21)/4).sum())
    return float(l0),float(m),float(gamma),float(strike),float(ir)

class Book:
    def __init__(self,xi):
        self.xi=xi
        self.l0,self.m,self.gamma,self.strike,self.ir=initial(xi)
    def mark(self,t,l,x,g):
        pp,u,w,accr,c0,f0,fb=features(float(t),self.xi,JUMP_MEAN)
        l=np.asarray(l)[...,None];x=np.asarray(x)[...,None]
        dfw=old.df(t,u,x)*w
        f=dens(f0,l)
        d=(dfw*f).sum(axis=-1)
        rb=(dfw*dens(fb,l)).sum(axis=-1)
        ar=self.gamma*RV*(rb-self.m*d)+R0*d
        dp=old.df(t,pp,x); rp=dp*surv(c0,l)
        cln=old.CLN*.25*rp.sum(axis=-1)+rp[...,-1]+ar
        ann=.25*rp.sum(axis=-1)+(dfw*f*accr).sum(axis=-1)
        cds=(1-R0)*d-old.CDS*ann
        auction=d-ar-old.CDS*ann
        irann=.25*dp.sum(axis=-1)
        irs=g-dp[...,-1]-self.ir*irann
        return np.stack((cln,cds,irs,self.strike*d-ar,auction,ann,irann,d),axis=-1)
    def target(self,t,l,x,g):
        a=1e-5
        lo=np.maximum(l-a,0)
        up=self.mark(t,l+a,x,g);dn=self.mark(t,lo,x,g)
        dh=(up-dn)/(l+a-lo)[...,None]
        dx=(self.mark(t,l,x+a,g)-self.mark(t,l,x-a,g))/(2*a)
        nh=-(N*dh[...,0,None]+SWAP_HOLD*dh[...,3,None])/dh[...,CDS_IDX]
        ni=-(N*dx[...,0,None]+SWAP_HOLD*dx[...,3,None]+nh*dx[...,CDS_IDX])/dx[...,2,None]
        return nh,ni

def transition(rng,l,dt,theta):
    d=np.exp(-K*dt); c=SIG**2*(-np.expm1(-K*dt))/(4*K)
    return c*rng.noncentral_chisquare(4*K*theta/SIG**2,l*d/c)

def root(f0,d,h):
    # Solve f0 u + d u^2/2 = h, under the linearly interpolated nonnegative intensity.
    return np.clip(2*h/(f0+np.sqrt(np.maximum(0,f0*f0+2*d*h))),0,1)

def paths(book,n,steps,seed,force):
    rng=np.random.default_rng(seed); rjump=np.random.default_rng(seed+7391); events_rng=np.random.default_rng(seed+882)
    xi=book.xi;eta=JUMP_MEAN
    theta=TH-xi*eta/K
    dt=1/DAYS; er=math.exp(-old.A*dt)
    l=np.empty((steps+1,n)); x=np.empty_like(l); cash=np.empty_like(l)
    l[0]=book.l0;x[0]=0;cash[0]=1
    thresholds=events_rng.exponential(size=n); acc=np.zeros(n)
    if force:
        date=events_rng.integers(1,steps+1,n); fr=events_rng.uniform(.005,.995,n)
    else:
        date=np.full(n,steps+1);fr=np.zeros(n)
    evt=np.full(n,np.nan); jump_days={}
    for j in range(1,steps+1):
        c=l[j-1]; out=transition(rng,c,dt,theta)
        k=rjump.poisson(xi*dt,n)
        jc=np.flatnonzero(k)
        segs={}
        for q in jc:
            ts=np.sort(rjump.uniform(0.,1.,size=k[q]))
            sizes=rjump.exponential(eta,k[q])
            points=[]; a=0.; u=c[q]
            for b,size in zip(ts,sizes):
                y=transition(rjump,u,(b-a)*dt,theta)
                points.append((a,b,u,y))
                jump_days.setdefault(j,[]).append((q,b,y,y+size))
                a=b;u=y+size
            y=transition(rjump,u,(1-a)*dt,theta)
            points.append((a,1.,u,y));segs[q]=points;out[q]=y
        l[j]=out
        x[j]=er*x[j-1]+old.SR*math.sqrt(-math.expm1(-2*old.A*dt)/(2*old.A))*rng.standard_normal(n)
        cash[j]=cash[j-1]*np.exp(.5*(old.alpha((j-1)*dt)+x[j-1]+old.alpha(j*dt)+x[j])*dt)
        mass=.5*(c+out)*dt
        for q,ss in segs.items():
            mass[q]=sum((b-a)*(u+y)*dt*.5 for a,b,u,y in ss)
        if not force:
            hit=(date>steps)&(acc+mass>=thresholds)
            date[hit]=j
            cond=np.flatnonzero(hit&(k==0))
            fr[cond]=root(c[cond],out[cond]-c[cond],(thresholds[cond]-acc[cond])/dt)
            for q in np.flatnonzero(hit&(k>0)):
                rem=(thresholds[q]-acc[q])/dt
                for a,b,u,y in segs[q]:
                    area=.5*(u+y)*(b-a)
                    if rem<=area+1e-16:
                        fr[q]=a+(b-a)*root(u,y-u,min(rem,area)/(b-a));break
                    rem-=area
        hit=date==j
        evt[hit]=c[hit]+fr[hit]*(out[hit]-c[hit])
        for q in np.flatnonzero(hit&(k>0)):
            for a,b,u,y in segs[q]:
                if fr[q]<=b+1e-14:
                    evt[q]=u+(y-u)*(fr[q]-a)/(b-a);break
        acc+=mass
    recu=events_rng.uniform(size=n)
    r=recovery(recu,evt,book.m,book.gamma)
    proxy_r=recovery(events_rng.uniform(size=n),evt,book.m,book.gamma)
    # Half the time the hedge uses the same recovery print; otherwise it uses a distinct conditional draw.
    proxy_r=np.where(events_rng.uniform(size=n)<.5,r,proxy_r)
    return l,x,cash,date,fr,evt,r,proxy_r,jump_days

def cash_at_default(strike,notionals,accr,r,proxy):
    payoff=np.stack([np.full_like(r,1-R0)]*4+[1-r],axis=-1)-old.CDS*accr[:,None]
    rec_cash=N*r[:,None]+notionals*payoff
    value=np.stack([r,r,r,proxy,r],axis=-1)
    return rec_cash+SWAP_HOLD*(strike-value)

def stats(v):
    return dict(median_abs=float(np.median(abs(v))),p95_abs=float(np.quantile(abs(v),.95)),
                worst=float(np.min(v)),mean=float(np.mean(v))) if len(v) else None

def run(xi,n,steps,seed,force):
    b=Book(xi)
    l,x,bank,date,fr,event_h,r,proxy,jumps=paths(b,n,steps,seed,force)
    aa=b.mark(0.,b.l0,0.,1.)
    nc,ni=b.target(0.,np.array(b.l0),np.array(0.),1.)
    h=np.broadcast_to(nc,(n,5)).copy(); ir=np.broadcast_to(ni,(n,5)).copy()
    cash=(-N*aa[0]-h*aa[CDS_IDX]-ir*aa[2]-SWAP_HOLD*aa[3])
    fee=abs(h)*old.HALF_CDS*aa[5]+abs(ir)*old.HALF_IRS*aa[6]+SWAP_HOLD*REC_HALF*aa[7]
    gap=np.full((n,5),np.nan)
    gap_mat=np.full((n,5),np.nan)
    exact_15pp=np.full((n,2),np.nan)
    jump_rows=[];pending=None
    for i in range(1,steps+1):
        t=i/DAYS;prev=((i-1)//Q)*Q
        gr=bank[i]/bank[prev]
        r1=old.alpha((i-1)/DAYS)+x[i-1]
        r2=old.alpha(t)+x[i]
        def at(q,f):
            bt=bank[i-1,q]*np.exp((r1[q]*f+.5*(r2[q]-r1[q])*f*f)/DAYS)
            xx=x[i-1,q]+f*(x[i,q]-x[i-1,q])
            return bt,xx,bt/bank[prev,q]
        for q,f,before,after in jumps.get(i,[]):
            if date[q]<i or (date[q]==i and fr[q]<=f):
                continue
            _,rx,gg=at(q,f)
            tau=(i-1+f)/DAYS
            delta=b.mark(tau,after,rx,gg)-b.mark(tau,before,rx,gg)
            vals=N*delta[0]+h[q]*delta[CDS_IDX]+ir[q]*delta[2]+SWAP_HOLD*delta[3]
            jump_rows.append([q,tau,before,after,*vals])
        hit=np.flatnonzero(date==i);alive=date>i
        mm=b.mark(t,l[i],x[i],1. if i%Q==0 else gr)
        if hit.size:
            f=fr[hit];u=(i-1+f)/DAYS
            accr=(i-1+f-prev)/DAYS
            bt,xx,gg=at(hit,f)
            p=np.array([b.mark(ti,li,ri,g) for ti,li,ri,g in zip(u,event_h[hit],xx,gg)])
            credit_mark=N*p[:,0,None]+h[hit]*p[:,CDS_IDX]+SWAP_HOLD*p[:,3,None]
            paid=cash_at_default(b.strike,h[hit],accr,r[hit],proxy[hit])
            gap[hit]=paid-credit_mark
            gap_mat[hit]=r[hit,None]-np.stack([r[hit],r[hit],r[hit],proxy[hit],r[hit]],axis=-1)
            # Original controlled 25%/40% example, with a same-index recovery swap.
            x15=cash_at_default(b.strike,h[hit],accr,np.full(len(hit),.25),np.full(len(hit),.25))-credit_mark
            exact_15pp[hit]=x15[:,[1,2]]
            cash[hit]+=paid/bt[:,None];h[hit]=0.
        if i%Q==0:
            cash[alive]+=(N*old.CLN-h[alive]*old.CDS)*.25/bank[i,alive,None]
            cash+=ir*(gr-1-b.ir*.25)[:,None]/bank[i,:,None]
        if hit.size:
            cash[hit]+=ir[hit]*mm[hit,2,None]/bank[i,hit,None]
            fee[hit]+=abs(ir[hit])*old.HALF_IRS*mm[hit,6,None]/bank[i,hit,None]
            ir[hit]=0.
        if pending is not None:
            cnew,inew=pending
            dh=cnew[alive,1:]-h[alive,1:]
            di=inew[alive,1:]-ir[alive,1:]
            cash[alive,1:]-=(dh*mm[alive][:,CDS_IDX[1:]]+di*mm[alive,2,None])/bank[i,alive,None]
            fee[alive,1:]+=(abs(dh)*old.HALF_CDS*mm[alive,5,None]+abs(di)*old.HALF_IRS*mm[alive,6,None])/bank[i,alive,None]
            h[alive,1:]+=dh;ir[alive,1:]+=di
            pending=None
        if i%5==0 and i+1<steps:
            pending=b.target(t,l[i],x[i],1. if i%Q==0 else gr)
        if i==steps:
            cash[alive]+=(N*mm[alive,0,None]+h[alive]*mm[alive][:,CDS_IDX]+ir[alive]*mm[alive,2,None]+SWAP_HOLD*mm[alive,3,None])/bank[i,alive,None]
            fee[alive]+=(abs(h[alive])*old.HALF_CDS*mm[alive,5,None]+abs(ir[alive])*old.HALF_IRS*mm[alive,6,None]+SWAP_HOLD*REC_HALF*mm[alive,7,None])/bank[i,alive,None]
    hit=date<=steps
    js=np.array(jump_rows,float).reshape(-1,9)
    net=cash-fee
    def corr(y,z):
        return float(np.corrcoef(y,z)[0,1]) if len(y)>1 else None
    ma=np.exp(-RB*event_h[hit])
    d=dict(xi=xi,jump_mean=JUMP_MEAN,diffusion_theta=TH-xi*JUMP_MEAN/K,initial_intensity=b.l0,
           matched_strike=b.strike,beta_centering=b.m,recovery_tilt=b.gamma,
           initial_fixed_payout_cds_pv=float(aa[1]),initial_recovery_swap_pv=float(aa[3]),
           initial_auction_cds_pv=float(aa[4]),initial_cds_notionals=nc.tolist(),initial_irs_notionals=ni.tolist(),
           paths=n,seed=seed,forced=force,defaults=int(hit.sum()),observed_predefault_spread_jumps=len(js),
           paths_with_jumps=int(len(set(js[:,0]))),mean_default_recovery=float(r[hit].mean()) if hit.any() else None,
           recovery_intensity_correlation=corr(r[hit],event_h[hit]),
           conditional_recovery_mean_intensity_correlation=corr(ma,event_h[hit]),
           exact_25pc_vs_fixed_40pc=dict(no_swap=stats(exact_15pp[hit,0]),matched_swap=stats(exact_15pp[hit,1])),
           policies={name:dict(mean_pnl=float(net[:,i].mean()),sd_pnl=float(net[:,i].std(ddof=1)),
                               es95_loss=float(np.sort(-net[:,i])[-math.ceil(n*.05):].mean()),
                               mean_fee=float(fee[:,i].mean()),gap=stats(gap[hit,i]),jump=stats(js[:,4+i]))
                       for i,name in enumerate(NAMES)})
    return d,(date,fr,event_h,r,proxy,net,fee,gap,gap_mat,js)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--paths",type=int,default=1000)
    a=p.parse_args()
    if a.paths<2:p.error("need >=2 paths")
    a.out.mkdir(parents=True,exist_ok=False)
    summary=dict(prior_study_p95_under_15pt_mismatch=LEGACY_GAP,policies=list(NAMES),python=platform.python_version(),
                 numpy=np.__version__,scipy=scipy.__version__)
    for name,xi,seed,force in [("cir",0.,78341,False),("jcir",EXPO,78341,False),
                               ("forced_jcir",EXPO,928841,True)]:
        d,v=run(xi,a.paths,2*DAYS,seed,force)
        summary[name]=d
        date,f,x,r,proxy,net,fee,gap,basis,js=v
        with (a.out/(name+"_paths.csv")).open("w",newline="",encoding="utf-8") as g:
            w=csv.writer(g);w.writerow(["path","policy","default_year","hazard_at_default","note_recovery",
                                       "alternative_recovery","net_pnl_usd","friction_usd","default_gap_usd"])
            for i in range(a.paths):
                hit=np.isfinite(x[i])
                for j,key in enumerate(NAMES):
                    w.writerow([i,key,(date[i]-1+f[i])/DAYS if hit else "",x[i] if hit else "",r[i] if hit else "",
                                proxy[i] if hit else "",net[i,j],fee[i,j],gap[i,j] if hit else ""])
        if len(js):
            with (a.out/(name+"_jump_events.csv")).open("w",newline="",encoding="utf-8") as g:
                w=csv.writer(g);w.writerow(["path","year","hazard_before","hazard_after",*NAMES]);w.writerows(js)
        print(name,d["defaults"],d["observed_predefault_spread_jumps"],flush=True)
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
if __name__=="__main__":main()

