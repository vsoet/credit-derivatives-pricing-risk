"""Build exact-mid loss witness data from the published tranche inverse study."""
from pathlib import Path
import csv
import json
import sys

def export(root):
    study=root/"research/tranche-inverse"
    i=json.loads((study/"results/inverse_results.json").read_bytes())
    with (study/"results/implied_laws.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    sys.path.insert(0,str(study))
    import inverse as inv
    import numpy as np
    prefix="p_loss_gt_30_exact_mid_"
    lows=np.array([float(r[prefix+"min"]) for r in rows])
    highs=np.array([float(r[prefix+"max"]) for r in rows])
    mid=np.array(i["quote_mid_bp"])
    for law in (lows,highs):
        inv.check(law,mid,np.zeros(5))
        assert np.min(law)>=0.
    lowq=inv.A@lows
    highq=inv.A@highs
    assert i["names"]==125 and len(rows)==126 and len(mid)==5
    assert all(int(r["defaults"])==k and abs(float(r["portfolio_loss"])-k*48/10000)<1e-12 for k,r in enumerate(rows))
    atoms=[[48*k,float(l),float(h)] for k,(l,h) in enumerate(zip(lows,highs))]
    vals=[sum(a[j] for a in atoms if a[0]>3000) for j in (1,2)]
    assert np.max(abs(np.array(vals)-i["bounds"]["p_loss_gt_30"]["observed_mids_exact"]))<1e-10
    ends=[round(a*100) for a in i["detachment"]]
    quotes=[dict(tranche=f"{a}–{b}%",mid=float(m),low=float(l),high=float(h))
            for a,b,m,l,h in zip(ends,ends[1:],mid,lowq,highq)]
    data=dict(version=1,names=125,pd=i["pd"],atoms=atoms,quotes=quotes)
    dest=root/"docs/sandbox/tranche-tail-data.json"
    dest.write_bytes((json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())

if __name__=="__main__":
    export(Path(__file__).resolve().parents[1])
