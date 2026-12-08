'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
require(path.resolve(__dirname,'../docs/sandbox/engine.js'));
const E=globalThis.RiskEngine;
const read=p=>JSON.parse(fs.readFileSync(path.resolve(__dirname,'../'+p),'utf8'));
let count=0;
const check=(a,b,t)=>{assert.ok(Math.abs(a-b)<=t,String(a)+' != '+b);count++};
const stock=read('results/steps_5_to_6.json');
const base=E.priceBook(E.quotes,.4,0,0);
[.01,.015,.02,.025,.03].forEach((h,j)=>check(base.base[j],h,2e-13));
check(base.cln,stock.note_issue_coupon,2e-12);
check(base.h0.ratio*E.N,stock.protection_notional,.001);
check(base.bookDefault,4943.61576,.0001);
check(base.bookShock,0,1e-6);
check(E.priceBook(E.quotes,.4,25,0).bookShock,.02,.025);
const shock=E.priceBook(E.quotes,.4,22,18);
assert.notEqual(shock.h0.ratio,shock.h1.ratio);
check(shock.shocked[2]-E.quotes[2],22,1e-12);
check(E.stressQuotes(E.quotes,0,20)[4]-E.quotes[4],20,1e-12);
for(const R of [.1,.4,.8]){
 const h=E.bootstrap(E.quotes,R);
 E.T.forEach((t,j)=>{const l=E.legs(h,t);check(1e4*(1-R)*l.loss/l.ann,E.quotes[j],1e-9);});
}
assert.throws(()=>E.bootstrap([900,10,95,110,125],.4),/3Y/);
assert.throws(()=>E.bootstrap(E.quotes,.81),/Recovery/);
assert.match(E.priceBook(E.quotes,.4,-180,0).stressError,/nonnegative/);
assert.match(E.priceBook(E.quotes,.4,0,200).stressError,/nonnegative|minimum/);
assert.equal(E.priceBook([0,0,0,0,0],.4).h0.method,'one-sided +1 bp');
check(E.student(-2.131846786326649,4),.05,2e-12);
const fixture=read('tests/sandbox-basket-oracle.json');
for(const f of ['gaussian','student_t'])for(const rho of [.2,.7]){
 const p=E.pmf(E.pd5,rho,f==='gaussian'?null:4);
 const q=fixture[f+'_'+rho].pmf;
 p.forEach((x,k)=>check(x,q[k],3e-7));
 check(p.reduce((a,b)=>a+b,0),1,1e-13);
 check(E.etl(p,.4,0,.6),E.pd5.reduce((a,b)=>a+b,0)/10,3e-6);
 const e=E.etl(p,.4,0,.15)*.15+E.etl(p,.4,.15,.3)*.15+E.etl(p,.4,.3,.6)*.3;
 check(e,E.pd5.reduce((a,b)=>a+b,0)*.06,3e-6);
}
for(const df of [3,40]){
 const j=E.pmf(E.pd5,.95,df);
 check(j.reduce((a,b)=>a+b,0),1,1e-13);
 check(E.etl(j,.8,.8,.95),0,1e-13);
}
check(E.pmf(Array(10).fill(0),.95,3)[0],1,1e-13);
check(E.pmf(Array(10).fill(1),.95,3)[10],1,1e-13);
assert.throws(()=>E.etl(Array(11).fill(0),.4,.3,.2),/Detachment/);
console.log(count+' numerical checks passed, plus edge-case guards.');
