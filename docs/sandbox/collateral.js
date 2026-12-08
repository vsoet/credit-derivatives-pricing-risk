"use strict";
const XvaScenarios = (() => {
  const labels = Object.freeze({
    separate_unmargined_10d: "Separate sets · No collateral",
    net_unmargined_0d: "Netted · No collateral",
    net_unmargined_10d: "Netted · No collateral",
    net_threshold_vm_10d: "Netted · Threshold VM",
    net_tight_vm_10d: "Netted · Full daily VM",
    net_tight_vm_im_0d: "Netted · Full daily VM + IM",
    net_tight_vm_im_10d: "Netted · Full daily VM + IM",
    net_tight_vm_im_20d: "Netted · Full daily VM + IM",
    net_tight_vm_im_10d_segregate_vm: "Netted · VM + IM · No VM reuse",
    separate_tight_vm_im_10d: "Separate sets · Full daily VM + IM"
  });
  const windows = {
    0: ["net_unmargined_0d", "net_tight_vm_im_0d"],
    10: ["net_unmargined_10d", "net_threshold_vm_10d", "net_tight_vm_10d",
      "net_tight_vm_im_10d", "net_tight_vm_im_10d_segregate_vm",
      "separate_unmargined_10d", "separate_tight_vm_im_10d"],
    20: ["net_tight_vm_im_20d"]
  };
  const correlations = [0, 0.2, 0.7];
  const measures = ["cva_usd", "cva_se_usd", "cds_dva_usd", "ref_in_mpor_cva_usd", "vm_fva_cost_usd", "im_funding_cost_usd"];
  const defaults = Object.freeze({rho: 0.7, days: 10, policy: "net_tight_vm_im_10d"});
  function indexRows(data) {
    if (data.version !== 1 || data.paths !== 500000 || !Array.isArray(data.rows) || data.rows.length !== 30) {
      throw new Error("Unexpected study data");
    }
    const records = new Map();
    const key = (r, name) => r + "/" + name;
    for (const row of data.rows) {
      if (!correlations.includes(row.rho) || !Object.hasOwn(windows, row.mpor) || !windows[row.mpor].includes(row.name) ||
          !measures.every(m => Number.isFinite(row[m]) && (m === "vm_fva_cost_usd" || row[m] >= 0)) ||
          row.ref_in_mpor_cva_usd > row.cva_usd + 1e-7 || records.has(key(row.rho, row.name))) {
        throw new Error("Invalid or duplicate study scenario");
      }
      records.set(key(row.rho, row.name), Object.freeze({...row}));
    }
    return (rho, days) => {
      if (!correlations.includes(rho) || !Object.hasOwn(windows, days)) return [];
      return windows[days].map(name => records.get(key(rho, name)));
    };
  }
  return {indexRows, labels, defaults};
})();
if (typeof module === "object" && module.exports) module.exports = XvaScenarios;
if (typeof document !== "undefined") {
  const $ = id => document.getElementById("xva-" + id);
  const currency = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"});
  const dollar = n => currency.format(n);
  const {defaults, labels} = XvaScenarios;
  let lookup;
  const controls = [$("rho"), $("days"), $("case"), $("reset")];
  function render() {
    const rho = Number($("rho").value), days = Number($("days").value);
    const rows = lookup(rho, days);
    if (!rows.length) return;
    const prior = $("case").value;
    const selected = rows.find(row => row.name === prior) ||
      rows.find(row => labels[row.name] === labels[prior]) ||
      rows.find(row => labels[row.name] === labels[defaults.policy]) || rows[0];
    if (Array.from($("case").options, o => o.value).join() !== rows.map(row => row.name).join()) {
      $("case").replaceChildren(...rows.map(row => new Option(labels[row.name], row.name)));
    }
    $("case").value = selected.name;
    $("cva").textContent = dollar(selected.cva_usd);
    $("se").textContent = "Monte Carlo standard error: " + dollar(selected.cva_se_usd);
    $("funding").textContent = dollar(selected.vm_fva_cost_usd + selected.im_funding_cost_usd);
    $("gap").textContent = dollar(selected.ref_in_mpor_cva_usd);
    $("status").textContent = labels[selected.name] + " · ρ = " + rho.toFixed(1) + " · " +
      (days ? days + " business days" : "Same-day closeout") + " · Precomputed from 500,000 paths";
    const vm = rows.find(row => row.name === "net_tight_vm_10d");
    const im = rows.find(row => row.name === "net_tight_vm_im_10d");
    const base = rows.find(row => row.name === "net_unmargined_10d");
    $("delta").textContent = vm && im && base
      ? "For the netted book, daily VM cuts CVA from " + dollar(base.cva_usd) + " to " + dollar(vm.cva_usd) +
        ". Adding IM saves another " + dollar(vm.cva_usd - im.cva_usd) + " of CVA and adds " +
        dollar(im.im_funding_cost_usd) + " of IM funding cost."
      : rows.length === 1
        ? "Only full daily VM plus IM was tested at 20 days. No matched uncollateralized comparison is available."
        : "The same-day comparison uses the default day’s closing mark, not an intraday mark.";
    $("rows").replaceChildren(...rows.map(row => {
      const tr = document.createElement("tr");
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = labels[row.name];
      if (row === selected) {
        tr.className = "xva-selected";
        const hint = document.createElement("span");
        hint.className = "xva-current";
        hint.textContent = "Selected";
        th.append(" ", hint);
      }
      tr.append(th);
      for (const m of ["cva_usd", "cds_dva_usd", "vm_fva_cost_usd", "im_funding_cost_usd"]) {
        const td = document.createElement("td");
        td.textContent = dollar(row[m]);
        tr.append(td);
      }
      return tr;
    }));
  }
  if ($("status")) {
    fetch("collateral-scenarios.json").then(response => {
      if (!response.ok) throw new Error("Scenario data unavailable");
      return response.json();
    }).then(data => {
      lookup = XvaScenarios.indexRows(data);
      $("reset").addEventListener("click", () => {
        $("rho").value = defaults.rho;
        $("days").value = defaults.days;
        $("case").replaceChildren(new Option(labels[defaults.policy], defaults.policy));
        render();
      });
      controls.slice(0, 3).forEach(c => c.addEventListener("change", render));
      render();
      controls.forEach(c => { c.disabled = false; });
    }).catch(() => {
      $("status").classList.add("error");
      $("status").textContent = "Could not load the verified scenarios. Use the study or CSV link below.";
    });
  }
}
