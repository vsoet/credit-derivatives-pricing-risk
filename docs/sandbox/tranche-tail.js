"use strict";
const TrancheTail = (() => {
  const min = 1500, max = 6000, preset = 3000;
  function exceedance(atoms, cut, slot) {
    return atoms.reduce((sum, a) => sum + (a[0] > cut ? a[slot] : 0), 0);
  }
  function validated(data) {
    if (data.version !== 1 || data.names !== 125 || !Array.isArray(data.atoms) || data.atoms.length !== 126 ||
        !Array.isArray(data.quotes) || data.quotes.length !== 5) throw Error("Invalid witness catalogue");
    data.atoms.forEach((a,i) => {
      if (!Array.isArray(a) || a.length !== 3 || a[0] !== i*48 || !a.slice(1).every(p => Number.isFinite(p) && p >= 0)) {
        throw Error("Invalid loss atom");
      }
    });
    for (const j of [1,2]) {
      if (Math.abs(exceedance(data.atoms,-1,j)-1)>1e-9 || Math.abs(data.atoms.reduce((s,a)=>s+a[0]*a[j]/6000,0)-data.pd)>1e-9 ||
          !Number.isFinite(data.pd)) throw Error("Invalid witness mass or marginal");
    }
    for (const q of data.quotes) {
      if (typeof q.tranche !== "string" || ![q.mid,q.low,q.high].every(Number.isFinite) ||
          Math.max(Math.abs(q.mid-q.low),Math.abs(q.mid-q.high))>2e-6) throw Error("Quote mismatch");
    }
    return data;
  }
  return {min,max,preset,exceedance,validated};
})();
if (typeof module === "object" && module.exports) module.exports=TrancheTail;
if (typeof document !== "undefined" && document.getElementById("tail-plot")) {
  const E=id=>document.getElementById("tail-"+id);
  const {min,max,preset,exceedance,validated}=TrancheTail;
  const read=E("threshold"), reset=E("reset"), svg=E("plot");
  const pct=p=>(p*100).toFixed(2)+"%";
  function draw(data) {
    const a=data.atoms;
    const ymax=Math.max(.05,.05*Math.ceil(Math.max(exceedance(a,min,1),exceedance(a,min,2))/.05));
    const x=v=>59+(v-min)/(max-min)*382;
    const y=v=>173-v/ymax*146;
    const node=(tag,attributes,content)=>{
      const s=document.createElementNS("http://www.w3.org/2000/svg",tag);
      for (const [k,v] of Object.entries(attributes)) s.setAttribute(k,v);
      if (content!==undefined) s.textContent=content;
      svg.append(s);
      return s;
    };
    for(let j=0;j<=4;j++){
      const f=ymax*j/4;
      node("line",{x1:x(min),x2:x(max),y1:y(f),y2:y(f),class:"grid"});
      node("text",{x:51,y:y(f)+4,"text-anchor":"end"},(100*f).toFixed(1).replace(/\.0$/,"")+"%");
    }
    for(const t of [1500,3000,4500,6000]) node("text",{x:x(t),y:193,"text-anchor":"middle"},t/100+"%");
    node("text",{x:59,y:16},"Probability loss exceeds threshold");
    node("text",{x:250,y:215,"text-anchor":"middle"},"Portfolio loss threshold");
    for(const [j,cls] of [[1,"base"],[2,"stress tail-dash"]]) {
      let d="M"+x(min)+","+y(exceedance(a,min,j));
      for(const [b] of a) if(b>min) d+=" H"+x(b)+" V"+y(exceedance(a,b,j));
      node("path",{d,class:cls,fill:"none","stroke-width":2.5});
    }
    const mark=node("line",{y1:y(ymax),y2:y(0),class:"tail-marker"});
    const dots=[node("circle",{r:4,class:"tail-low-dot"}),node("circle",{r:4,class:"tail-high-dot"})];
    return cut=>{
      const q=[exceedance(a,cut,1),exceedance(a,cut,2)];
      mark.setAttribute("x1",x(cut)); mark.setAttribute("x2",x(cut));
      dots.forEach((d,i)=>{d.setAttribute("cx",x(cut)); d.setAttribute("cy",y(q[i]));});
      return q;
    };
  }
  fetch("tranche-tail-data.json").then(r=>{if (!r.ok) throw Error("Witness data unavailable"); return r.json();})
    .then(validated).then(data=>{
      const move=draw(data);
      for (const q of data.quotes) {
        const tr=document.createElement("tr");
        const th=document.createElement("th");
        th.scope="row"; th.textContent=q.tranche; tr.append(th);
        for(const n of [q.mid,q.low,q.high]){
          const td=document.createElement("td");
          td.textContent=n.toFixed(2)+" bp"; tr.append(td);
        }
        E("quotes").append(tr);
      }
      function render(){
        const cut=Number(read.value), label=(cut/100).toFixed(1)+"%";
        const [lo,hi]=move(cut);
        read.setAttribute("aria-valuetext",label+" portfolio loss");
        E("cut").textContent=label; E("low").textContent=pct(lo); E("high").textContent=pct(hi);
        E("status").textContent="Above "+label+": "+pct(lo)+" versus "+pct(hi)+". Same five quotes; no browser recalibration.";
      }
      read.addEventListener("input",render);
      reset.addEventListener("click",()=>{read.value=preset;render();});
      render();
      read.disabled=false; reset.disabled=false;
    }).catch(()=>{
      E("status").classList.add("error");
      E("status").textContent="Could not load the loss distributions. See the study for the verified comparison.";
    });
}
