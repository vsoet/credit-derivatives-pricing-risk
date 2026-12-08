'use strict';
(() => {
  const el = id => document.getElementById(id);
  const data = JSON.parse(el('cva-data').textContent);
  const render = () => {
    const item = data.find(row => row.copula === el('model').value &&
      row.rho === Number(el('rho').value) && row.settlement_days === Number(el('lag').value));
    if (!item) return;
    for (const [output, key] of [['total', 'cva_upfront_bp'], ['pending', 'cva_pending_pv_bp'],
      ['running', 'risky_fair_running_bp']]) el(output).textContent = item[key].toFixed(2) + ' bp';
  };
  for (const id of ['model', 'rho', 'lag']) el(id).addEventListener('change', render);
  render();
})();
