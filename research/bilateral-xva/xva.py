"""Synthetic bilateral credit XVA. Values and signs are from the CLN issuer desk."""
from dataclasses import dataclass, asdict
from pathlib import Path
import argparse
import csv
import json
import numpy as np
from scipy.special import ndtr, ndtri, roots_legendre, log_ndtr

BD=260
T=5*BD
Q=BD//4
REVEAL=2*BD
N=1_000_000.
RATE=.03
REF_LGD=SELLER_LGD=ISSUER_LGD=.60
DEALER_H=.025
ISSUER_H=.018
SIGNAL_LOADING=.75
VM_COST,VM_BENEFIT,IM_COST,NOTE_BENEFIT=.006,.002,.008,.004
DAY=np.arange(T+1)
D=np.exp(-RATE*DAY/BD)
INT=-np.expm1(-RATE*np.arange(T+51)/BD)/RATE
ACCR=(((DAY-1)%Q)+1)/BD

def hazard_integral(t):
    return .01*np.minimum(t,1)+.015*np.clip(t-1,0,2)+.02*np.maximum(t-3,0)

def reference_mass(order=32):
    """Bucket masses for unconditional, revealed stress, revealed calm."""
    p=-np.expm1(-hazard_integral(DAY/BD))
    x,w=roots_legendre(order)
    dp=np.diff(p)
    u=p[:-1,None]+dp[:,None]*(1+x)/2
    ls=2*ndtr(-SIGNAL_LOADING*ndtri(u)/np.sqrt(1-SIGNAL_LOADING**2))
    stress=dp*(ls@w)/2
    return np.column_stack([np.zeros(3),np.stack((dp,stress,2*dp-stress))])

MASS=reference_mass()
SURV=1-np.cumsum(MASS,axis=1)

def state(day, stress):
    return np.where(day>=REVEAL,np.where(stress,1,2),0)

class Contract:
    def __init__(self,maturity,notional,coupon,note=False):
        self.maturity=maturity
        def tables(s):
            cash=np.where((DAY>0)&(DAY%Q==0)&(DAY<=maturity),notional*s/4,0.)
            if note:
                cash[maturity]+=notional
            payout=np.where((DAY>0)&(DAY<=maturity),notional*((1-REF_LGD if note else REF_LGD)+s*ACCR),0.)
            per=D*(cash*SURV+payout*MASS)
            tail=np.cumsum(per[:,::-1],axis=1)[:,::-1]-per
            return cash,payout,tail/(SURV*D)
        if coupon is None:
            val0=tables(0.)[2][0,0]
            val1=tables(1.)[2][0,0]
            coupon=((notional if note else 0.)-val0)/(val1-val0)
        self.coupon=coupon
        self.cash,self.payout,self.mark=tables(coupon)
        self.cash_cum=np.cumsum(D*self.cash)

    def window(self,start,close,ref,stress):
        """Time-zero PV of suspended cash plus live ex-close replacement."""
        before=np.minimum(start-1,ref-1).clip(0,T)
        after=np.minimum(close,ref-1).clip(0,T)
        d=ref.clip(0,T)
        c=close.clip(0,T)
        return (self.cash_cum[after]-self.cash_cum[before]
                +np.where((ref>=start)&(ref<=close)&(ref<=self.maturity),D[d]*self.payout[d],0.)
                +np.where(ref>close,D[c]*self.mark[state(close,stress),c],0.))

NOTE=Contract(T,N,None,note=True)
LONG=Contract(T,N,None)
SHORT=Contract(3*BD,-.55*N,-.012)
BOOK=np.stack((LONG.mark,SHORT.mark))

@dataclass(frozen=True)
class CSA:
    name:str
    net:bool
    threshold_receive:float
    threshold_post:float
    im_receive:float
    im_post:float
    mpor:int
    vm:bool=True
    reuse_vm:bool=True
    def __post_init__(self):
        if min(self.threshold_receive,self.threshold_post,self.im_receive,self.im_post)<0:
            raise ValueError("negative CSA threshold or IM")
        if not isinstance(self.mpor,int) or not 0<=self.mpor<=50:
            raise ValueError("MPOR must be integer 0 to 50 business days")

CASES=(
    CSA("separate_unmargined_10d",False,0,0,0,0,10,False),
    CSA("net_unmargined_0d",True,0,0,0,0,0,False),
    CSA("net_unmargined_10d",True,0,0,0,0,10,False),
    CSA("net_threshold_vm_10d",True,15e3,10e3,0,0,10),
    CSA("net_tight_vm_10d",True,0,0,0,0,10),
    CSA("net_tight_vm_im_0d",True,0,0,25e3,25e3,0),
    CSA("net_tight_vm_im_10d",True,0,0,25e3,25e3,10),
    CSA("net_tight_vm_im_20d",True,0,0,25e3,25e3,20),
    CSA("net_tight_vm_im_10d_segregate_vm",True,0,0,25e3,25e3,10,True,False),
    CSA("separate_tight_vm_im_10d",False,0,0,25e3,25e3,10),
)

def copula(draw,rho,ref_issuer=.25,dealer_issuer=.30):
    corr=np.array([[1.,rho,ref_issuer],[rho,1.,dealer_issuer],[ref_issuer,dealer_issuer,1.]])
    try:
        chol=np.linalg.cholesky(corr)
    except np.linalg.LinAlgError as exc:
        raise ValueError("latent matrix must be positive definite") from exc
    z=draw[:,:3]@chol.T
    e=-log_ndtr(-z)
    ref=np.where(e[:,0]<.01,e[:,0]/.01,np.where(e[:,0]<.04,1+(e[:,0]-.01)/.015,3+(e[:,0]-.04)/.02))
    stress=SIGNAL_LOADING*z[:,0]+np.sqrt(1-SIGNAL_LOADING**2)*draw[:,3]<0
    return ref,e[:,1]/DEALER_H,e[:,2]/ISSUER_H,stress

def bucket(t):
    return np.maximum(1,np.ceil(np.minimum(t,(T+100)/BD)*BD)).astype(int)

def vm_target(mark,csa):
    if not csa.vm:
        return np.zeros_like(mark)
    return np.maximum(mark-csa.threshold_receive,0)-np.maximum(-mark-csa.threshold_post,0)

def residual(pv,pv_vm,pv_im_receive,pv_im_post):
    net=pv-pv_vm
    return np.maximum(net-pv_im_receive,0),np.maximum(-net-pv_im_post,0)

def vm_cost(balance,reuse):
    return VM_COST*np.maximum(-balance,0)-reuse*VM_BENEFIT*np.maximum(balance,0)

def note_effects(ref,issuer,stress):
    rb,ib=bucket(ref),bucket(issuer)
    stop=np.minimum(np.minimum(rb,ib),T)
    # If reference arrives earlier on the same day, the unpaid note claim is fixed.
    exposure=np.where(ref<issuer,NOTE.payout[rb.clip(0,T)],
        NOTE.mark[state(ib-1,stress),(ib-1).clip(0,T)]*np.exp(RATE/BD))
    dva=np.where((ib<=T)&(ib<=rb),ISSUER_LGD*D[ib.clip(0,T)]*exposure,0.)
    return dva,NOTE_BENEFIT*N*INT[stop]

def simulate(csa,ref,dealer,issuer,stress):
    rb=bucket(ref)
    fb=bucket(np.minimum(dealer,issuer))
    dealer_first=dealer<issuer
    last=(fb-1).clip(0,T)
    close=np.maximum(fb,last+csa.mpor).clip(0,T+50)
    dlast=D[last]
    zero=lambda: np.zeros_like(ref)
    cva,dva,funding_vm,funding_im,gap=(zero() for _ in range(5))
    cash=(LONG.window(fb,close,rb,stress),SHORT.window(fb,close,rb,stress))
    groups=((BOOK.sum(axis=0),cash[0]+cash[1],T,1.),) if csa.net else (
        (BOOK[0],cash[0],T,.5),(BOOK[1],cash[1],3*BD,.5))
    for marks,value,maturity,share in groups:
        active=(fb<=maturity)&(fb<=rb)
        stop=np.minimum(np.minimum(rb,fb),maturity)
        balance=vm_target(marks,csa)
        posted=csa.im_post*share
        received=csa.im_receive*share
        pre=balance[state(last,stress),last]
        pos,neg=residual(value,dlast*pre,dlast*received,dlast*posted)
        cva+=np.where(active&dealer_first,SELLER_LGD*pos,0.)
        dva+=np.where(active&~dealer_first,ISSUER_LGD*neg,0.)
        gap+=np.where(active&dealer_first&(rb<=close),SELLER_LGD*pos,0.)
        daily_vm=vm_cost(balance,csa.reuse_vm)[:,:-1]*np.diff(INT[:T+1])
        prefix=np.column_stack((np.zeros(3),np.cumsum(daily_vm,axis=1)))
        ix=np.minimum(stop,REVEAL)
        sig=state(stop,stress)
        funding_vm+=prefix[0,ix]+prefix[sig,stop]-prefix[sig,ix]
        # Funding after party default uses the frozen interest-bearing balance.
        # Principal and cash margin accrue at RATE, so discounted carry is flat.
        funding_vm+=np.where(active,dlast*(close-fb)/BD*vm_cost(pre,csa.reuse_vm),0.)
        funding_im+=posted*IM_COST*(INT[stop]+np.where(active,dlast*(close-fb)/BD,0.))
    return dict(cva=cva,cds_dva=dva,vm_fva_cost=funding_vm,im_funding_cost=funding_im,ref_in_mpor_cva=gap)

def stats(x):
    return float(x.mean()),float(x.std(ddof=1)/np.sqrt(x.size))

def experiments(n,seed):
    if n<2:
        raise ValueError("need at least two paths")
    draw=np.random.default_rng(seed).standard_normal((n,4))
    rows=[]
    for rho in (0.,.2,.7):
        ref,dealer,issuer,stress=copula(draw,rho)
        nd,nf=note_effects(ref,issuer,stress)
        pr,pc,pi=((x<=5).mean() for x in (ref,dealer,issuer))
        joint=((ref<=5)&(dealer<=5)).mean()
        constants=dict(rho=rho,paths=n,seed=seed,ref_pd_5y=float(pr),dealer_pd_5y=float(pc),
                       issuer_pd_5y=float(pi),joint_ref_dealer_pd_5y=float(joint),
                       realized_5y_indicator_corr=float((joint-pr*pc)/np.sqrt(pr*(1-pr)*pc*(1-pc))),
                       dealer_first_5y=float(((dealer<issuer)&(dealer<=5)).mean()),
                       issuer_first_5y=float(((issuer<dealer)&(issuer<=5)).mean()),
                       both_parties_default_within_10bd=float(((np.minimum(dealer,issuer)<np.minimum(ref,5))&
                           (np.abs(dealer-issuer)<10/BD)).mean()))
        for k,v in (("issuer_cln_dva",nd),("note_fva_benefit",nf)):
            m,se=stats(v)
            constants.update({k+"_usd":m,k+"_se_usd":se})
        metrics=[simulate(c,ref,dealer,issuer,stress) for c in CASES]
        base=metrics[2]["cva"]
        for csa,met in zip(CASES,metrics):
            total_funding=met["vm_fva_cost"]+met["im_funding_cost"]-nf
            xva=-met["cva"]+met["cds_dva"]+nd-total_funding
            row={**constants,**asdict(csa)}
            for k,v in {**met,"net_funding_cost":total_funding,"issuer_book_adjustment":xva,
                        "paired_cva_saved":base-met["cva"]}.items():
                m,se=stats(v)
                row.update({k+"_usd":m,k+"_se_usd":se})
            rows.append(row)
    return rows

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paths",type=int,default=500_000)
    ap.add_argument("--seed",type=int,default=90382)
    ap.add_argument("--out",type=Path,default=Path("results"))
    args=ap.parse_args()
    rows=experiments(args.paths,args.seed)
    args.out.mkdir(exist_ok=True,parents=True)
    meta=dict(notional=N,model_business_days=BD,clean_long_running_bp=-LONG.coupon*1e4,
              clean_note_coupon_bp=NOTE.coupon*1e4,clean_short_received_bp=-SHORT.coupon*1e4,
              clean_book_pv_usd=float(LONG.mark[0,0]+SHORT.mark[0,0]-NOTE.mark[0,0]))
    (args.out/"scenarios.json").write_bytes((json.dumps({"parameters":meta,"scenarios":rows},indent=2,allow_nan=False)+"\n").encode())
    with (args.out/"scenarios.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

if __name__=="__main__":
    main()
