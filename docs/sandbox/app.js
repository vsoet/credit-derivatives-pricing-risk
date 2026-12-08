(function(){
  'use strict';
  const E=globalThis.RiskEngine, el=id=>document.getElementById(id);
  const n=(value,k=2)=>new Intl.NumberFormat('en-US',{minimumFractionDigits:k,maximumFractionDigits:k}).format(value);
  const usd=value=>value===null||value===undefined?'—':(value<0?'−$':'$')+n(Math.abs(value),2);
  const pct=(value,k=2)=>n(value*100,k)+'%';
  const state={}, fields={}, defaults={};
  let book=null, dist=null, pendingKey='', serial=0, timer, frame=0;
  const NS='http://www.w3.org/2000/svg';
  function element(tag,attrs,text){
    const o=document.createElementNS(NS,tag);
    for(const [k,v] of Object.entries(attrs))o.setAttribute(k,String(v));
    if(text!==undefined)o.textContent=text;
    return o;
  }
  const line=(x1,y1,x2,y2,k='axis')=>element('line',{x1,y1,x2,y2,class:k});
  const label=(x,y,s,middle=false)=>element('text',{x,y,'text-anchor':middle?'middle':'start'},s);
  const put=(id,text)=>{el(id).textContent=text;};
  function status(id,s,bad=false){put(id,s);el(id).classList.toggle('error',bad);}
  function control(parent,id,title,min,max,step,initial){
    const block=document.createElement('div');block.className='control';
    const name=document.createElement('label');name.htmlFor=id+'-range';name.textContent=title;
    const slider=document.createElement('input'), entry=document.createElement('input');
    for(const [input,type] of [[slider,'range'],[entry,'number']]){
      input.type=type;input.id=id+'-'+type;input.min=min;input.max=max;input.step=step;
      input.setAttribute('aria-label',title+(type==='number'?' numeric entry':''));
      input.addEventListener('input',()=>{
        const v=input.valueAsNumber;state[id]=Number.isFinite(v)&&v>=min&&v<=max?v:NaN;
        input.setAttribute('aria-invalid',Number.isNaN(state[id])?'true':'false');
        if(Number.isFinite(state[id]))(type==='number'?slider:entry).value=v;
        schedule();
      });
    }
    defaults[id]=initial;fields[id]=[slider,entry];set(id,initial);
    block.append(name,slider,entry);el(parent).append(block);
  }
  function set(id,v){
    state[id]=v;
    for(const input of fields[id]) {input.value=id.startsWith('cds')&&input.type==='number'?v.toFixed(2):v;input.setAttribute('aria-invalid','false');}
  }
  E.T.forEach((t,i)=>control('curve-controls','cds'+i,t+'Y CDS (bp)',0,1200,.01,E.quotes[i]));
  control('curve-controls','recovery','Recovery (%)',10,80,1,40);
  control('curve-controls','parallel','Parallel shock (bp)',-200,200,1,0);
  control('curve-controls','steepener','Steepener shock (bp at 10Y)',-200,200,1,0);
  control('basket-controls','rho','Latent correlation (ρ)',0,.95,.01,.2);
  control('basket-controls','df','Student-t degrees of freedom (ν)',3,40,1,4);
  control('basket-controls','attach','Attachment (% of portfolio)',0,99,1,15);
  control('basket-controls','detach','Detachment (% of portfolio)',1,100,1,30);
  el('reset-curve').addEventListener('click',()=>{
    for(const id of ['cds0','cds1','cds2','cds3','cds4','recovery','parallel','steepener'])set(id,defaults[id]);
    schedule();
  });
  el('reset-basket').addEventListener('click',()=>{
    for(const id of ['rho','df','attach','detach'])set(id,defaults[id]);
    el('marginals').value='research';el('heat-model').value='student';schedule();
  });
  control('lock-controls','note-rec','Actual note recovery (%)',0,100,1,25);
  control('lock-controls','swap-rec','Swap settlement recovery (%)',0,100,1,25);
  control('lock-controls','strike-rec','Swap fixed recovery strike (%)',0,100,1,40);
  control('lock-controls','lock-size','Swap notional (% of note)',0,200,1,100);
  el('lock-reset').addEventListener('click',()=>{for(const id of ['note-rec','swap-rec','strike-rec','lock-size'])set(id,defaults[id]);schedule();});
  el('lock-match').addEventListener('click',()=>{if(Number.isFinite(state['note-rec']))set('swap-rec',state['note-rec']);schedule();});
  el('lock-mismatch').addEventListener('click',()=>{set('swap-rec',40);schedule();});
  el('marginals').addEventListener('change',schedule);
  el('heat-model').addEventListener('change',schedule);
  function clear(ids){for(const id of ids)el(id).replaceChildren();}
  function table(tbody,rows){
    el(tbody).replaceChildren(...rows.map(r=>{
      const tr=document.createElement('tr');
      r.forEach((t,j)=>{const c=document.createElement(j?'td':'th');if(!j)c.scope='row';c.textContent=t;tr.append(c);});
      return tr;
    }));
  }
  function hazardChart(b){
    const s=el('hazard');s.replaceChildren();
    const top=Math.max(.005,...b.base,...(b.stressed||[]))*1.12;
    const x=t=>56+48*t,y=v=>201-170*v/top;
    for(let k=0;k<=4;k++){const v=k*top/4;s.append(line(x(0),y(v),x(10),y(v),'grid'),label(2,y(v)+4,pct(v,1)));}
    s.append(line(x(0),y(0),x(10),y(0)),line(x(0),31,x(0),201));
    [0,...E.T].forEach(t=>s.append(label(x(t),222,t+'Y',true)));
    for(const [h,cls] of [[b.base,'base'],[b.stressed,'stress']]){
      if(!h)continue;
      let d='M'+x(0)+' '+y(h[0]);
      E.T.forEach((t,j)=>{d+=' H'+x(t);if(j<4)d+=' V'+y(h[j+1]);});
      s.append(element('path',{d,fill:'none',class:cls,'stroke-width':3,'stroke-dasharray':cls==='stress'?'6 5':'none'}));
    }
  }
  let curveKey='';
  function curve(){
    const qs=E.T.map((t,i)=>state['cds'+i]), nums=[...qs,state.recovery,state.parallel,state.steepener];
    const key=nums.join('|');
    if(key===curveKey)return;curveKey=key;
    const ids=['coupon','stress-coupon','ratio','stress-ratio','shock','note-shock','jump','note-jump'];
    try{
      if(nums.some(x=>!Number.isFinite(x)))throw new Error('Enter a value in the allowed range for each curve input.');
      book=E.priceBook(qs,state.recovery/100,state.parallel,state.steepener);
      const b=book;
      put('coupon',pct(b.cln,4));put('stress-coupon',b.stressed?pct(b.stressCln,4):'—');put('ratio',b.h0?n(b.h0.ratio,6):'—');
      put('ratio-note',b.h0?b.h0.method:'No usable CS01 bump');
      put('stress-ratio',b.h1?n(b.h1.ratio,6):'—');
      put('stress-ratio-note',b.h1?b.h1.method:'No usable stressed CS01');
      put('shock',usd(b.bookShock));put('note-shock',usd(b.noteShock));put('jump',usd(b.bookDefault));put('note-jump',usd(b.noteDefault));
      status('curve-status',b.stressError?'Shock cannot be priced: '+b.stressError:
        (!b.h0?'Curve fitted, but a CS01 hedge could not be sized.':'Both curves fitted. Shocked 5Y default probability: '+pct(b.stressPD)),Boolean(b.stressError||!b.h0));
      hazardChart(b);
      table('curve-rows',E.T.map((t,i)=>[t+'Y',n(qs[i])+' bp',n(b.shocked[i])+' bp',pct(b.base[i],4),b.stressed?pct(b.stressed[i],4):'—']));
    }catch(e){
      book=null;ids.forEach(id=>put(id,'—'));put('ratio-note','');put('stress-ratio-note','');
      clear(['hazard','curve-rows']);status('curve-status','Base curve cannot be priced: '+e.message,true);
    }
  }
  let worker=null;
  try{worker=new Worker('worker.js');}
  catch{worker=null;}
  if(worker){
    worker.onmessage=e=>accept(e.data);
    worker.onerror=()=>{
      worker.terminate();worker=null;pendingKey='';schedule();
    };
  }
  function send(pd,key){
    const id=++serial, rho=state.rho,df=state.df;pendingKey=key;
    status('basket-status','Recalculating the loss distribution…');
    clearTimeout(timer);
    timer=setTimeout(()=>{
      const msg={id,key,rho,df,pd};
      if(worker){worker.postMessage(msg);return;}
      try{accept({...msg,g:E.pmf(pd,rho),t:E.pmf(pd,rho,df)});}
      catch(e){accept({...msg,error:e.message});}
    },45);
  }
  function accept(msg){
    if(msg.id!==serial)return;
    if(msg.error){dist=null;clear(['loss','heat','loss-rows']);['g-etl','t-etl','mean-loss'].forEach(id=>put(id,'—'));status('basket-status',msg.error,true);return;}
    dist=msg;renderBasket();
  }
  function definedTranche(){return Number.isFinite(state.attach)&&Number.isFinite(state.detach)&&state.attach<state.detach;}
  function basket(){
    const pd=el('marginals').value==='linked'?(book?.stressed?Array(10).fill(book.stressPD):null):E.pd5;
    if(!pd||![state.recovery,state.rho,state.df].every(Number.isFinite)||!Number.isInteger(state.df)){
      serial++;clearTimeout(timer);dist=null;pendingKey='';
      clear(['loss','heat','loss-rows']);['g-etl','t-etl','mean-loss'].forEach(id=>put(id,'—'));
      status('basket-status',pd?'Check recovery, correlation and degrees of freedom.':'Linked basket requires a valid shocked CDS curve.',true);return;
    }
    const key=[state.rho,state.df,pd.join(',')].join('|');
    if(dist?.key===key){
      if(pendingKey!==key){serial++;clearTimeout(timer);pendingKey=key;}
      renderBasket();
    }else if(pendingKey!==key)send(pd,key);
  }
  function lossPlot(d,R,a,b){
    const s=el('loss');s.replaceChildren();const axis=218,w=476,max=Math.max(.05,...d.g,...d.t)*1.05;
    const x=k=>60+(k+.5)*w/11, y=p=>axis-175*p/max;
    const bound=f=>Math.min(536,Math.max(60,x(10*f/(1-R))));
    if(b>a)s.append(element('rect',{x:bound(a),y:40,width:Math.max(0,bound(b)-bound(a)),height:178,fill:'#e7efe8'}));
    for(let i=0;i<=4;i++){
      const p=i*max/4;s.append(line(60,y(p),536,y(p),'grid'),label(5,y(p)+4,pct(p,0)));
    }
    for(let i=0;i<=10;i++){
      const g=d.g[i],t=d.t[i],xx=x(i);
      for(const [v,c,dx,k] of [[g,'#006052',-15,'Gaussian'],[t,'#a44823',1,'Student-t']]){
        const r=element('rect',{x:xx+dx,y:y(v),width:14,height:axis-y(v),fill:c,rx:2});
        r.append(element('title',{},k+' · '+i+' defaults · '+pct(v,4)));s.append(r);
      }
      s.append(label(xx,239,pct((1-R)*i/10,0),true));
    }
    s.append(line(60,axis,536,axis));
  }
  function heatPlot(d,R,a,b){
    const s=el('heat');s.replaceChildren();const x=z=>100+285*z,y=z=>307-270*z, mod=el('heat-model').value;
    const pm=mod==='student'?d.t:d.g,m=20;
    for(let i=0;i<m;i++)for(let j=i;j<m;j++){
      const lo=i/m, hi=(j+1)/m, v=E.etl(pm,R,lo,hi), z=Math.sqrt(v);
      const color='rgb('+Math.round(239-239*z)+','+Math.round(246-150*z)+','+Math.round(243-161*z)+')';
      const cell=element('rect',{x:x(lo),y:y(hi),width:285/m-.6,height:270/m-.6,fill:color,class:'click-cell'});
      cell.append(element('title',{},pct(lo,0)+'–'+pct(hi,0)+' tranche: '+pct(v)));
      cell.addEventListener('click',()=>{set('attach',i*5);set('detach',(j+1)*5);schedule();});
      s.append(cell);
    }
    for(let i=0;i<=4;i++){const k=i/4;s.append(label(x(k),329,pct(k,0),true),label(42,y(k)+4,pct(k,0)));}
    s.append(line(100,307,385,307),line(100,37,100,307),label(242,352,'Attachment',true),
      element('text',{x:22,y:168,transform:'rotate(-90 22 168)','text-anchor':'middle'},'Detachment'));
    if(b>a){
      const dot=element('circle',{cx:x(a),cy:y(b),r:6,fill:'#eab36d',stroke:'#172e34','stroke-width':2,'pointer-events':'none'});
      s.append(dot);
    }
  }
  function renderBasket(){
    if(!dist)return;
    const R=state.recovery/100,a=state.attach/100,b=state.detach/100,valid=definedTranche();
    const modelName=el('marginals').value==='linked'?'Linked single-name five-year PD: '+pct(dist.pd[0]):'Ten fixed synthetic marginal PDs';
    status('basket-status',valid?modelName+'.':modelName+'. Detachment must exceed attachment.',!valid);
    put('g-etl',valid?pct(E.etl(dist.g,R,a,b)):'—');put('t-etl',valid?pct(E.etl(dist.t,R,a,b)):'—');
    put('mean-loss',pct(dist.pd.reduce((d,p)=>d+p,0)*(1-R)/10));
    lossPlot(dist,R,a,b);heatPlot(dist,R,a,b);
    table('loss-rows',dist.g.map((p,i)=>[i,pct((1-R)*i/10),pct(p,5),pct(dist.t[i],5)]));
  }
  function lock(){
    const ids=['lock-note','lock-pay','lock-basis','lock-plain','lock-hedged','lock-baseline'];
    try{
      const v=E.recoveryLock(state['note-rec']/100,state.recovery/100,state['swap-rec']/100,state['strike-rec']/100,state['lock-size']/100,book?.bookDefault??null);
      [v.noteChange,v.payoff,v.residual,v.plain,v.hedged,book?.bookDefault].forEach((x,j)=>put(ids[j],usd(Number.isFinite(x)&&Math.abs(x)<1e-7?0:x)));
      const source='CDS payout recovery from the curve panel: '+pct(state.recovery/100,0)+'. ';
      status('lock-status',source+(v.plain===null?'Settlement cash only. A valid shocked curve and base hedge are needed for total default P&L.':'The original CDS hedge and shocked marks are held fixed.'),false);
    }catch(e){ids.forEach(id=>put(id,'—'));status('lock-status','Enter recoveries from 0% to 100% and a swap notional from 0% to 200%. Curve recovery must also be valid.',true);}
  }
  function schedule(){
    if(frame)return;
    frame=requestAnimationFrame(()=>{frame=0;curve();basket();lock();});
  }
  schedule();
})();
