from pathlib import Path
import csv,json,hashlib
import numpy as np
p=Path("../CIR_HEDGE_STUDY/results/forced_gap_paths.csv")
with p.open(newline="",encoding="utf-8") as f:
    x=np.array([float(r["default_gap_usd"]) for r in csv.DictReader(f) if r["policy"]=="weekly_cds_irs"])
assert len(x)==1000
a=x-150000
b=a+150000
metric=lambda v:float(np.quantile(abs(v),.95))
r=dict(paths=len(x),source_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
       original_25_vs_40_p95_usd=metric(a),illustrative_matched_40_lock_p95_usd=metric(b),
       base_equal_recovery_p95_usd=metric(x),max_reconciliation_error_usd=float(np.max(abs(x-b))))
assert abs(r["original_25_vs_40_p95_usd"]-167633.6851265264)<1e-6
Path("results/legacy_control.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
print(r)

