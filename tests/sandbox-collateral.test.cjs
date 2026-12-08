"use strict";
const assert = require("node:assert/strict");
const study = require("../research/bilateral-xva/results/scenarios.json");
const data = require("../docs/sandbox/collateral-scenarios.json");
const {indexRows, defaults} = require("../docs/sandbox/collateral.js");
const lookup = indexRows(data);
for (const rho of [0, 0.2, 0.7]) {
  for (const [days, count] of [[0, 2], [10, 7], [20, 1]]) {
    const group = lookup(rho, days);
    assert.equal(group.length, count);
    for (const row of group) {
      const source = study.scenarios.find(r => r.rho === rho && r.mpor === days && r.name === row.name);
      assert.ok(source);
      for (const k of Object.keys(row)) assert.equal(row[k], source[k]);
    }
  }
}
assert.deepEqual(lookup(.5, 10), []);
assert.deepEqual(lookup(.7, 15), []);
const row = lookup(defaults.rho, defaults.days).find(r => r.name === defaults.policy);
assert.equal(row.cva_usd.toFixed(2), "78.39");
assert.equal(row.ref_in_mpor_cva_usd.toFixed(2), "78.17");
assert.equal(row.im_funding_cost_usd.toFixed(2), "830.74");
assert.equal((row.vm_fva_cost_usd + row.im_funding_cost_usd).toFixed(2), "864.15");
assert.equal(lookup(.7, 20)[0].cva_usd.toFixed(2), "154.48");
assert.throws(() => indexRows({...data, rows: data.rows.slice(1)}));
assert.throws(() => indexRows({...data, rows: data.rows.map((row, i) => i ? row : {...row, cva_usd: -10})}));
assert.throws(() => indexRows({...data, rows: [...data.rows.slice(1), data.rows[1]]}));
console.log("All 30 projections match the bilateral XVA study; malformed and unsupported inputs checked.");
