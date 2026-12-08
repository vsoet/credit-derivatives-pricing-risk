/* Pure synthetic pricing and basket routines. No dependencies or network calls. */
(function (g) {
  'use strict';
  const T = [1, 3, 5, 7, 10], rate = .03, N = 1e6;
  const quotes = [60.225469100572624, 79.86286572231975, 94.97309205247001, 108.92912856428195, 126.56919963716534];
  const pd5 = [.06445085064896872,.07699305476313696,.08708706907801804,.09623025955380454,.10934866113950945,.1228798239352532,.13613403823954673,.14997406796015567,.16733233050756166,.19064658310684013];
  function moments(k, dt) {
    const x = k * dt;
    if (Math.abs(x) < .01) {
      return [dt*(1-x/2+x*x/6-x**3/24+x**4/120-x**5/720),dt*dt*(.5-x/3+x*x/8-x**3/30+x**4/144-x**5/840)];
    }
    const e=Math.exp(-x);
    return [-Math.expm1(-x)/k,(-Math.expm1(-x)-x*e)/(k*k)];
  }
  function legs(h, years) {
    let s=1, sched=0, accr=0, loss=0, seg=0;
    for (let q=1; q<=years*4; q++) {
      const b=q*.25, a=b-.25;
      if (b>T[seg]) seg++;
      const lambda=h[seg], w=lambda*s*Math.exp(-rate*a);
      const [i0,i1]=moments(lambda+rate,.25);
      loss+=w*i0; accr+=w*i1;
      s*=Math.exp(-lambda*.25);
      sched+=.25*s*Math.exp(-rate*b);
    }
    return {sched,accr,loss,ann:sched+accr,principal:s*Math.exp(-rate*years),survival:s};
  }
  function guardRecovery(R) {
    if (!Number.isFinite(R)||R<.1||R>.8) throw new Error('Recovery must be between 10% and 80%.');
  }
  function bootstrap(bp, R) {
    guardRecovery(R);
    if(bp.length!==5 || bp.some(x=>!Number.isFinite(x)||x<0)) throw new Error('Enter five finite, nonnegative CDS spreads.');
    const h=[];
    for(let j=0;j<T.length;j++){
      const s=bp[j]/1e4, f=x=>{
        const l=legs([...h,x],T[j]); return (1-R)*l.loss-s*l.ann;
      };
      let lo=0,hi=.1;
      const flo=f(0);
      if(flo>1e-13) {
        const l=legs([...h,0],T[j]);
        throw new Error(T[j]+'Y quote is below '+((1-R)*l.loss/l.ann*1e4).toFixed(2)+' bp, the minimum for a nonnegative segment hazard.');
      }
      if(Math.abs(flo)<=1e-13){h.push(0);continue;}
      while(f(hi)<0&&hi<10)hi=Math.min(2*hi,10);
      if(f(hi)<0)throw new Error(T[j]+'Y calibration has no fit below the 1,000% hazard cap.');
      for(let i=0;i<52;i++){const m=(lo+hi)/2;if(f(m)<0)lo=m;else hi=m;}
      h.push((lo+hi)/2);
    }
    return h;
  }
  function mark5(h,R,cln,cds){
    const l=legs(h,5);
    return {note:l.principal+R*l.loss+cln*l.sched,cds:(1-R)*l.loss-cds*l.ann};
  }
  function cs01(bp,h,R,cln,cds) {
    const p=mark5(h,R,cln,cds);
    const bumped=d=>{try{return mark5(bootstrap(bp.map(x=>x+d),R),R,cln,cds);}catch{return null;}};
    const up=bumped(1), down=bumped(-1);
    if(!up&&!down)return null;
    const u=up||p, d=down||p, step=(up&&down)?2:1;
    const n=(u.note-d.note)/step, c=(u.cds-d.cds)/step;
    if(!Number.isFinite(c)||Math.abs(c)<1e-11)return null;
    return {ratio:-n/c, noteUsd:n*N, cdsUsd:c*N, method:up&&down?'central ±1 bp':up?'one-sided +1 bp':'one-sided −1 bp'};
  }
  function stressQuotes(bp,p,s){
    return bp.map((x,i)=>x+p+s*(T[i]-5)/5);
  }
  function priceBook(bp,R,p=0,s=0){
    const base=bootstrap(bp,R), l=legs(base,5), cln=(1-l.principal-R*l.loss)/l.sched;
    const h0=cs01(bp,base,R,cln,bp[2]/1e4), shocked=stressQuotes(bp,p,s);
    const result={base,cln,h0,shocked,basePD:1-l.survival};
    try{
      const h=bootstrap(shocked,R), m=mark5(h,R,cln,bp[2]/1e4), sl=legs(h,5);
      const h1=cs01(shocked,h,R,cln,bp[2]/1e4);
      const ratio=h0?.ratio, baseCds=mark5(base,R,cln,bp[2]/1e4).cds;
      Object.assign(result,{stressed:h,stressPD:1-sl.survival,stressCln:(1-sl.principal-R*sl.loss)/sl.sched,h1,
        noteShock:(m.note-1)*N,noteDefault:(R-m.note)*N,
        bookShock:h0?((m.note-1)+ratio*(m.cds-baseCds))*N:null,
        bookDefault:h0?((R-m.note)+ratio*((1-R)-m.cds))*N:null});
    }catch(e){result.stressError=e.message;}
    return result;
  }

  // Normal cdf via an erf approximation; absolute error below 1e-7.
  function normal(x) {
    if (x===0)return .5;
    if(x>=9)return 1;if(x<=-9)return 0;
    const a=Math.abs(x)/Math.SQRT2,t=1/(1+.3275911*a);
    const tail=.5*t*(.254829592+t*(-.284496736+t*(1.421413741+t*(-1.453152027+t*1.061405429))))*Math.exp(-a*a);
    return x<0?tail:1-tail;
  }
  // Lanczos log-gamma and Lentz continued fraction for regularized incomplete beta.
  const L=[676.5203681218851,-1259.1392167224028,771.3234287776531,-176.6150291621406,12.507343278686905,-.13857109526572012,9.984369578019572e-6,1.5056327351493116e-7];
  function lg(z) {
    if(z<.5)return Math.log(Math.PI)-Math.log(Math.sin(Math.PI*z))-lg(1-z);
    z-=1;let x=.99999999999980993;
    for(let j=0;j<L.length;j++)x+=L[j]/(z+j+1);
    const t=z+7.5;
    return .9189385332046727+(z+.5)*Math.log(t)-t+Math.log(x);
  }
  function cf(a,b,x) {
    const tiny=1e-30, safe=v=>Math.abs(v)<tiny?(v<0?-tiny:tiny):v;
    let c=1,d=1/safe(1-(a+b)*x/(a+1)), f=d;
    for(let j=1;j<=160;j++){
      let k=j*(b-j)*x/((a+2*j-1)*(a+2*j));
      d=1/safe(1+k*d);c=safe(1+k/c);f*=c*d;
      k=-(a+j)*(a+b+j)*x/((a+2*j)*(a+2*j+1));
      d=1/safe(1+k*d);c=safe(1+k/c);const e=c*d;f*=e;
      if(Math.abs(e-1)<1e-13)return f;
    }
    throw new Error('Student-t probability did not converge.');
  }
  function beta(a,b,x){
    if(x<=0)return 0;if(x>=1)return 1;
    const q=Math.exp(lg(a+b)-lg(a)-lg(b)+a*Math.log(x)+b*Math.log1p(-x));
    return x<(a+1)/(a+b+2)?q*cf(a,b,x)/a:1-q*cf(b,a,1-x)/b;
  }
  function student(x,n){
    if(x===0)return .5;
    const b=beta(n/2,.5,n/(x*x+n))*.5;return x<0?b:1-b;
  }
  function inverse(p,cdf) {
    let lo=-1000,hi=1000;
    for(let j=0;j<50;j++){const m=(lo+hi)/2;if(cdf(m)<p)lo=m;else hi=m;}
    return (lo+hi)/2;
  }
  function gl(n){
    const out=[];
    for(let j=0;j<n;j++){
      let x=Math.cos(Math.PI*(j+.75)/(n+.5)),d;
      for(let k=0;k<20;k++){
        let a=1,b=x;
        for(let i=2;i<=n;i++){const c=((2*i-1)*x*b-(i-1)*a)/i;a=b;b=c;}
        d=n*(x*b-a)/(x*x-1);
        if(Math.abs(b/d)<2e-15)break;
        x-=b/d;
      }
      out.push([x,2/((1-x*x)*d*d)]);
    }
    return out;
  }
  function panels(breaks,n,density){
    const nw=gl(n), out=[];
    for(let j=1;j<breaks.length;j++){
      const h=(breaks[j]-breaks[j-1])/2, m=breaks[j]-h;
      for(const [z,w] of nw){const x=m+h*z;out.push([x,h*w*density(x)]);}
    }
    return out;
  }
  const zn=panels([-9,-6,-4,-3,-2,-1,0,1,2,3,4,6,9],12,z=>Math.exp(-z*z/2)/Math.sqrt(2*Math.PI));
  const scales=new Map();
  function scale(n){
    if(!scales.has(n)){
      const a=n/2,k=Math.log(2)+a*Math.log(a)-lg(a);
      scales.set(n,panels([0,.08,.18,.35,.55,.8,1,1.2,1.5,1.9,2.5,3.5,5.5],10,
        x=>Math.exp(k+(n-1)*Math.log(x)-a*x*x)));
    }
    return scales.get(n);
  }
  function pmf(pd,rho,df=null) {
    if(pd.length!==10||pd.some(p=>!Number.isFinite(p)||p<0||p>1)||
       !Number.isFinite(rho)||rho<0||rho>.95||
       (df!==null&&(!Number.isInteger(df)||df<3||df>40))) throw new Error('Invalid basket inputs.');
    // At 0/1 use deterministic probabilities rather than finite inverse-tail approximations.
    const th=pd.map(p=>p===0?-Infinity:p===1?Infinity:inverse(p,df===null?normal:x=>student(x,df)));
    const q=new Float64Array(11), v=new Float64Array(11), sd=Math.sqrt(1-rho), load=Math.sqrt(rho);
    for(const [sc,wc] of df===null?[[1,1]]:scale(df)){
      const threshold=th.map(t=>sc*t);
      for(const [z,w] of zn) {
        q.fill(0);q[0]=1;
        const f=load*z;
        for(let k=0;k<10;k++){
          const p=normal((threshold[k]-f)/sd);
          for(let j=k+1;j>0;j--)q[j]=q[j]*(1-p)+q[j-1]*p;
          q[0]*=1-p;
        }
        for(let j=0;j<=10;j++)v[j]+=q[j]*w*wc;
      }
    }
    const total=v.reduce((a,b)=>a+b,0), mean=v.reduce((a,b,j)=>a+b*j,0);
    if(Math.abs(total-1)>1e-7||Math.abs(mean-pd.reduce((a,b)=>a+b,0))>3e-5)
      throw new Error('Loss integration accuracy check failed for these inputs.');
    return Array.from(v,x=>x/total);
  }
  function etl(q,R,a,d){
    if(a<0||d>1||d<=a)throw new Error('Detachment must exceed attachment.');
    return q.reduce((v,p,k)=>v+p*Math.min(1,Math.max(0,((1-R)*k/10-a)/(d-a))),0);
  }
  function recoveryLock(note,reference,index,strike,share,baseGap=null){
    if([note,reference,index,strike].some(x=>!Number.isFinite(x)||x<0||x>1)||!Number.isFinite(share)||share<0||share>2||(baseGap!==null&&!Number.isFinite(baseGap))) throw new Error("Invalid settlement inputs.");
    const noteChange=N*(note-reference), payoff=N*share*(strike-index);
    return {noteChange,payoff,residual:noteChange+payoff,plain:baseGap===null?null:baseGap+noteChange,hedged:baseGap===null?null:baseGap+noteChange+payoff};
  }
  g.RiskEngine={T,rate,N,recoveryLock,quotes,pd5,legs,bootstrap,stressQuotes,priceBook,normal,student,pmf,etl};
})(globalThis);
