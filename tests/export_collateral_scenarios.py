"""Project the public bilateral XVA study's first-seed values into the sandbox."""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
original=json.loads((root/"research/bilateral-xva/results/scenarios.json").read_bytes())
keys=("rho","mpor","name","cva_usd","cva_se_usd","cds_dva_usd","ref_in_mpor_cva_usd",
      "vm_fva_cost_usd","im_funding_cost_usd")
rows=original["scenarios"]
assert len(rows)==30 and {(r["paths"],r["seed"]) for r in rows}=={(500000,90382)}
payload={"version":1,"paths":500000,"rows":[{k:r[k] for k in keys} for r in rows]}
(root/"docs/sandbox/collateral-scenarios.json").write_bytes(
    (json.dumps(payload,indent=2,allow_nan=False)+"\n").encode())
