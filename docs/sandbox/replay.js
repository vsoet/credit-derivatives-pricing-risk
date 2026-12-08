(function(){
  'use strict';
  const el=id=>document.getElementById(id);
  const svg=el('replay-chart'), path=el('replay-path'), select=el('replay-event');
  const prev=el('replay-prev'), next=el('replay-next');
  const NS='http://www.w3.org/2000/svg';
  const money=x=>(x<0?'−$':'$')+Math.abs(x).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
  const percent=x=>(100*x).toFixed(2)+'%';
  const year=x=>x.toFixed(3)+'y';
  let data=null;
  function node(tag,attrs,text){
    const e=document.createElementNS(NS,tag);
    for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));
    if(text!==undefined)e.textContent=text;
    return e;
  }
  const line=(x1,y1,x2,y2,attrs={})=>node('line',{x1,y1,x2,y2,...attrs});
  const txt=(x,y,s,center=false)=>node('text',{x,y,'text-anchor':center?'middle':'start'},s);
  function option(value,label){
    const e=document.createElement('option');e.value=value;e.textContent=label;return e;
  }
  function chart(p,e){
    const max=Math.max(.01,...p.timeseries.map(v=>v[1]))*1.12;
    const x=t=>57+239*t,y=h=>208-173*h/max;
    const points=p.timeseries.map(v=>x(v[0]).toFixed(2)+','+y(v[1]).toFixed(2)).join(' ');
    const nodes=[];
    for(let i=0;i<=4;i++){
      const h=i*max/4;nodes.push(line(57,y(h),535,y(h),{class:'grid'}),txt(4,y(h)+4,percent(h)));
    }
    for(let i=0;i<=4;i++)nodes.push(txt(x(i/2),231,(i/2).toFixed(1)+'y',true));
    nodes.push(line(57,208,535,208,{class:'axis'}),line(57,35,57,208,{class:'axis'}),
      node('polyline',{points,fill:'none',class:'base','stroke-width':2}));
    if(p.default){
      const k=x(p.default.time);
      nodes.push(line(k,35,k,208,{stroke:'#536272','stroke-dasharray':'4 4'}));
      nodes.push(node('text',{x:k+(p.default.time>1.6?-5:5),y:24,'text-anchor':p.default.time>1.6?'end':'start'},'Reference default'));
    }
    const xx=x(e.time);
    nodes.push(line(xx,35,xx,208,{class:'stress','stroke-dasharray':'4 4'}),
      line(xx,y(e.before),xx,y(e.after),{class:'stress','stroke-width':5}),
      node('circle',{cx:xx,cy:y(e.after),r:5,fill:'#a44823',stroke:'#fff','stroke-width':1.4}));
    svg.replaceChildren(...nodes);
    svg.setAttribute('aria-label','Saved reference hazard, path '+p.path+', selected jump at '+year(e.time)+' from '+percent(e.before)+' to '+percent(e.after)+'.');
  }
  function render(){
    const p=data.paths[Number(path.value)],j=Number(select.value),e=p.events[j];
    prev.disabled=j===0;next.disabled=j>=p.events.length-1;
    el('replay-status').textContent='Path '+p.path+' · jump '+(j+1)+' of '+p.events.length+' at '+year(e.time)+
      (p.default?' · reference defaults later at '+year(p.default.time)+'.':' · survives the two-year horizon.');
    el('replay-intensity').textContent=percent(e.before)+' → '+percent(e.after);
    el('replay-spread').textContent=e.spreadBefore.toFixed(1)+' → '+e.spreadAfter.toFixed(1)+' bp';
    el('replay-fixed').textContent=money(e.fixed);
    el('replay-locked').textContent=money(e.locked);
    chart(p,e);
  }
  function choosePath(){
    const p=data.paths[Number(path.value)];
    select.replaceChildren(...p.events.map((e,i)=>option(i,'Jump '+(i+1)+' · '+year(e.time))));
    select.value='0';render();
  }
  path.addEventListener('change',choosePath);
  select.addEventListener('change',render);
  prev.addEventListener('click',()=>{select.value=String(Number(select.value)-1);render();});
  next.addEventListener('click',()=>{select.value=String(Number(select.value)+1);render();});
  fetch('jump-replay.json').then(r=>{if(!r.ok)throw Error('Replay not available');return r.json();}).then(json=>{
    if(!Array.isArray(json.paths)||json.paths.length!==3||json.paths.some(p=>!p.events.length))throw Error('Incomplete replay');
    data=json;
    path.replaceChildren(...data.paths.map((p,i)=>option(i,p.label)));
    path.disabled=false;select.disabled=false;choosePath();
  }).catch(()=>{
    el('replay-status').classList.add('error');
    el('replay-status').textContent='Could not load the saved replay. The live calculators are still available.';
  });
})();
