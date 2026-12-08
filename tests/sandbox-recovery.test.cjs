'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
require(path.join(root,'docs/sandbox/engine.js'));
const E=RiskEngine, base=E.priceBook(E.quotes,.4).bookDefault;
const a=E.recoveryLock(.25,.4,.25,.4,1,base), b=E.recoveryLock(.25,.4,.4,.4,1,base);
const check=(v,w)=>assert.ok(Math.abs(v-w)<1e-7,String(v)+' vs '+w);
check(a.noteChange,-150000); check(a.payoff,150000); check(a.hedged,base); check(a.residual,0);
check(b.payoff,0); check(b.hedged,b.plain); check(b.residual,-150000);
check(E.recoveryLock(.25,.4,.30,.4,1,base).residual,-50000);
check(E.recoveryLock(.25,.4,.25,.4,.5,base).residual,-75000);
assert.equal(E.recoveryLock(.25,.4,.25,.4,1).hedged,null);
assert.throws(()=>E.recoveryLock(.25,.4,NaN,.4,1,base),/Invalid/);
const data=JSON.parse(fs.readFileSync(path.join(root,'docs/sandbox/jump-replay.json'),'utf8'));
const csv=fs.readFileSync(path.join(root,'research/jump-recovery/results/jcir_jump_events.csv'));
assert.equal(crypto.createHash('sha256').update(csv).digest('hex'),data.eventsSha256);
const ledger=csv.toString().trim().split(/\r?\n/).slice(1).map(row=>row.split(',').map(Number));
assert.equal(ledger.length,data.observedJumps);
assert.equal(data.paths.length,3);assert.ok(data.paths.some(p=>p.default));assert.ok(data.paths.some(p=>p.events.length>=3));
for(const p of data.paths){
  for (const e of p.events){
    const row=ledger.find(x=>x[0]===p.path&&Math.abs(x[1]-e.time)<1e-12);
    assert.ok(row);
    check(e.before,row[2]);check(e.after,row[3]);check(e.fixed,row[5]);check(e.locked,row[6]);
    assert.ok(e.after>e.before&&e.spreadAfter>e.spreadBefore);
    assert.ok(p.timeseries.some(x=>x[0]===e.time&&x[1]===e.before));
    assert.ok(p.timeseries.some(x=>x[0]===e.time&&x[1]===e.after));
    if(p.default)assert.ok(e.time<p.default.time);
  }
}
console.log('Recovery payoff, retained basis, missing-book state and replay provenance verified.');
