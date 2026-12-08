"""Export selected synthetic paths from the published, fixed-seed Jump-CIR run."""
import csv, hashlib, json, math, sys
from pathlib import Path
from collections import defaultdict
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
STUDY=ROOT/"research/jump-recovery"
sys.path.insert(0,str(STUDY))
import jcir_recovery as j
report=json.loads((STUDY/"results/summary.json").read_text())["jcir"]
assert report["paths"]==1000 and report["seed"]==78341 and not report["forced"]
steps=2*j.DAYS
model=j.Book(report["xi"])
l,x,bank,date,fr,evt,r,proxy,jumps=j.paths(model,report["paths"],steps,report["seed"],False)
source=STUDY/"results/jcir_jump_events.csv"
old=STUDY/"results/jcir_paths.csv"
with source.open(newline="") as f:
    recorded=list(csv.DictReader(f))
with old.open(newline="") as f:
    defrows=[row for row in csv.DictReader(f) if row["policy"]=="weekly_with_recovery_swap"]
regen=[]
for day,ev in jumps.items():
    for q,frac,before,after in ev:
        if date[q]<day or (date[q]==day and fr[q]<=frac):continue
        regen.append((int(q),day,float(frac),float(before),float(after)))
assert len(regen)==len(recorded)==report["observed_predefault_spread_jumps"]
by=defaultdict(list)
for (q,day,f,a,b),row in zip(regen,recorded):
    t=(day-1+f)/j.DAYS
    np.testing.assert_allclose([q,t,a,b],list(map(float,[row["path"],row["year"],row["hazard_before"],row["hazard_after"]])),atol=2e-14,rtol=0)
    prev=(day-1)//j.Q*j.Q
    x0=x[day-1,q]
    r1=j.old.alpha((day-1)/j.DAYS)+x0
    r2=j.old.alpha(day/j.DAYS)+x[day,q]
    bank_t=bank[day-1,q]*np.exp((r1*f+.5*(r2-r1)*f*f)/j.DAYS)
    rx=x0+f*(x[day,q]-x0)
    ma=model.mark(t,a,rx,bank_t/bank[prev,q])
    mb=model.mark(t,b,rx,bank_t/bank[prev,q])
    st=[10000*(j.old.CDS+v[1]/v[5]) for v in (ma,mb)]
    by[q].append(dict(time=t,before=a,after=b,spreadBefore=st[0],spreadAfter=st[1],
                      fixed=float(row["weekly_fixed_payout"]),locked=float(row["weekly_with_recovery_swap"])))
single=[i for i,v in by.items() if len(v)==1 and date[i]>steps]
ref=sorted(single,key=lambda i:by[i][0]["after"]-by[i][0]["before"])[len(single)//2]
multi=next(i for i,v in by.items() if len(v)>=3 and date[i]>steps)
failed=next(i for i in by if date[i]<=steps)
assert len({ref,multi,failed})==3
export=[]
for q,label in [(ref,"One jump, survives two years"),(multi,"Several jumps, survives two years"),(failed,"Jump(s), then reference default")]:
    failed=date[q]<=steps
    d=int(date[q]); events=by[q]
    row=defrows[q]; assert int(row["path"])==q
    default=None
    if failed:
        ft=(d-1+fr[q])/j.DAYS
        np.testing.assert_allclose([ft,evt[q],r[q]],list(map(float,[row["default_year"],row["hazard_at_default"],row["note_recovery"]])),atol=2e-12,rtol=0)
        default=dict(time=float(ft),hazard=float(evt[q]),recovery=float(r[q]))
    stop=default["time"] if failed else 2.
    points=[(n/j.DAYS,float(l[n,q])) for n in range(0,(d if failed else steps+1),4)]
    for v in events:
        points.extend([(v["time"],v["before"]),(v["time"],v["after"])])
    points.append((stop,default["hazard"] if failed else float(l[-1,q])))
    points.sort(key=lambda x:x[0])
    assert len(events)>0 and all(0<v["time"]<stop for v in events)
    export.append(dict(path=q,label=label,default=default,timeseries=points,events=events))
data=dict(seed=report["seed"],observedJumps=len(recorded),paths=export,
          eventsSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
          pathLedgerSha256=hashlib.sha256(old.read_bytes()).hexdigest())
(ROOT/"docs/sandbox/jump-replay.json").write_bytes((json.dumps(data,ensure_ascii=True,separators=(",",":"))+"\n").encode())
print("Matched all",len(recorded),"saved jump events; exported paths",*[x["path"] for x in export])
