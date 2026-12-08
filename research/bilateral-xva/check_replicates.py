"""Compare frozen outputs to same-seed replay and independent Monte Carlo."""
import math
import json
from pathlib import Path

for name in ("scenarios.csv","scenarios.json"):
    assert (Path("results")/name).read_bytes()==(Path("replay")/name).read_bytes(), name
a=json.loads(Path("results/scenarios.json").read_bytes())["scenarios"]
b=json.loads(Path("independent/scenarios.json").read_bytes())["scenarios"]
assert len(a)==len(b)==30
largest=(0.,None)
for r,s in zip(a,b):
    assert (r["rho"],r["name"],r["paths"])==(s["rho"],s["name"],s["paths"])
    assert r["seed"]!=s["seed"]
    for key in ("cva","cds_dva","vm_fva_cost","im_funding_cost","issuer_cln_dva","note_fva_benefit","paired_cva_saved"):
        error=math.hypot(r[key+"_se_usd"],s[key+"_se_usd"])
        diff=abs(r[key+"_usd"]-s[key+"_usd"])
        if not error:
            assert diff<1e-9,(key,diff)
        elif diff/error>largest[0]:
            largest=(diff/error,(r["rho"],r["name"],key))
assert largest[0]<4.,largest
print(f"Exact replay; max independent-run deviation {largest[0]:.3f} combined SE: {largest[1]}")
