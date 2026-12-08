"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {validated,exceedance}=require("../docs/sandbox/tranche-tail.js");
const data=validated(require("../docs/sandbox/tranche-tail-data.json"));
const study=require("../research/tranche-inverse/results/inverse_results.json");
const read=fs.readFileSync(path.join(__dirname,"../research/tranche-inverse/results/implied_laws.csv"),"utf8").trimEnd().split(/\r?\n/);
const header=read.shift().split(",");
const columns=["p_loss_gt_30_exact_mid_min","p_loss_gt_30_exact_mid_max"].map(key=>header.indexOf(key));
assert.equal(read.length,126);
read.forEach((r,i)=>{
  const entry=r.split(",");
  assert.deepEqual(data.atoms[i],[Number(entry[0])*48,...columns.map(c=>Number(entry[c]))]);
});
for(const j of [1,2]){
  const eq=study.bounds.p_loss_gt_30.observed_mids_exact[j-1];
  assert.ok(Math.abs(exceedance(data.atoms,3000,j)-eq)<1e-12);
  assert.equal(exceedance(data.atoms,6000,j),0);
  for(const [loss] of data.atoms) assert.ok(exceedance(data.atoms,loss,j)<=exceedance(data.atoms,loss-1,j));
}
assert.equal(exceedance([[2400,.3,.5],[2401,.2,.1]],2400,1),.2);
assert.throws(()=>validated({...data,atoms:data.atoms.slice(2)}));
assert.throws(()=>validated({...data,quotes:data.quotes.map(q=>({...q,high:q.high+10}))}));
console.log("126 loss atoms, exact-mid quotes, strict boundaries and two 30% tail witnesses verified.");
