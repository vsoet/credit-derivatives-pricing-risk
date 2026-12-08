"""Reconstruct quote selections from a revision ledger, as actually known at a decision."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import date
from math import isfinite
from pathlib import Path
import re

from v2_quote_input import FIELDS, QUOTE_TYPES, parse_row, to_utc

HEADER=("quote_id","revision","available_at","action",*FIELDS)
SERIES=("reference","currency","seniority","maturity","quote_type","convention","source")
WINDOWS=("train","validation","test")


def series(row):
    key=tuple(row[k].strip() if isinstance(row[k],str) else "" for k in SERIES)
    ref,currency,seniority,maturity,kind,convention,source=key
    if (not all(key) or kind not in QUOTE_TYPES or len(currency)!=3
            or not currency.isascii() or not currency.isalpha()):
        raise ValueError("invalid_series")
    return (ref,currency.upper(),seniority,date.fromisoformat(maturity).isoformat(),kind,convention,source)


def read_events(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f,strict=True)
        if tuple(reader.fieldnames or ())!=HEADER:
            raise ValueError("invalid quote ledger header")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"unknown availability for malformed CSV line {reader.line_num}")
            try:
                available=to_utc(row["available_at"])
            except ValueError as e:
                raise ValueError(f"cannot place quote ledger line {reader.line_num} in chronology") from e
            yield available,row


def snapshot(events, decision, max_age_hours, required):
    """Future rows with known delivery time cannot change an earlier snapshot.

    No fallback to older observations if the newest is cancelled, invalid or
    ambiguous. Every blocker on the required roster must be cleared explicitly.
    """
    if decision.tzinfo is None or decision.utcoffset() is None:
        raise ValueError("decision timestamp requires explicit UTC offset")
    if not isfinite(max_age_hours) or not 0<=max_age_hours<=8760:
        raise ValueError("max_age_hours outside [0,8760]")
    groups=defaultdict(list)
    issues=[]
    for available,row in events:
        if available>decision:
            continue
        # Fail closed for an identity that cannot be assigned even to a series.
        try:
            key=series(row)
        except (TypeError,ValueError) as e:
            raise ValueError("visible row cannot be mapped to a supported series") from e
        quote_id=row["quote_id"].strip()
        if not quote_id:
            issues.append({"series":key,"quote_id":"","reason":"missing_quote_id"})
            continue
        groups[(key[-1],quote_id)].append((available,key,row))
    by_series=defaultdict(list)
    for (_,qid),versions in groups.items():
        affected={key for _,key,_ in versions}
        try:
            if len(affected)!=1:
                raise ValueError("reused_quote_id_across_series")
            if not all(re.fullmatch(r"(0|[1-9][0-9]{0,8})",r["revision"]) for _,_,r in versions):
                raise ValueError("invalid_revision")
            versions.sort(key=lambda v:int(v[2]["revision"]))
            if [int(r["revision"]) for _,_,r in versions]!=list(range(len(versions))):
                raise ValueError("missing_or_duplicate_revision")
            if any(b[0]<=a[0] for a,b in zip(versions,versions[1:])):
                raise ValueError("nonincreasing_revision_availability")
            origin=to_utc(versions[0][2]["as_of"])
            for available,_,event in versions:
                if origin!=to_utc(event["as_of"]) or origin>available:
                    raise ValueError("changed_or_future_observation_timestamp")
            actions=[r["action"] for _,_,r in versions]
            if (actions[0]!="PUBLISH" or any(x!="CORRECT" for x in actions[1:-1])
                    or (len(actions)>1 and actions[-1] not in ("CORRECT","CANCEL"))):
                raise ValueError("invalid_event_sequence")
            a,key,latest=versions[-1]
            if latest["action"]=="CANCEL" and any(latest[k].strip() for k in ("bid","ask","recovery")):
                raise ValueError("cancel_has_quote_payload")
            by_series[key].append((origin,qid,a,latest))
        except ValueError as e:
            issues.extend({"series":key,"quote_id":qid,"reason":str(e)} for key in sorted(affected))

    blocked={tuple(i["series"]) for i in issues}
    selected=[]
    missing=[]
    for key in sorted(set(required)|set(by_series)|blocked):
        rows=by_series[key]
        reason=None
        if key in blocked:
            reason="invalid_visible_chain"
        elif not rows:
            reason="no_delivered_quote"
        else:
            newest=max(r[0] for r in rows)
            top=[r for r in rows if r[0]==newest]
            if len(top)!=1:
                reason="ambiguous_latest_observation"
            else:
                _,qid,a,current=top[0]
                if current["action"]=="CANCEL":
                    reason="latest_cancelled"
                else:
                    try:
                        _,_,row=parse_row({k:current[k] for k in FIELDS},decision,max_age_hours*3600)
                        selected.append(dict(row,quote_id=qid,revision=int(current["revision"]),
                                             available_at=a.isoformat(),series=key))
                    except ValueError as e:
                        reason=str(e)
        if reason is not None:
            missing.append({"series":key,"reason":reason,"required":key in required})
    return {"decision_utc":decision.isoformat(),"selected":selected,"missing":missing,
            "chain_errors":sorted(issues,key=lambda x:(x["series"],x["quote_id"],x["reason"])),
            "complete_required":not any(m["required"] for m in missing)}


def audit(ledger, plan):
    cfg=json.loads(plan.read_text(encoding="utf-8"))
    required=[series(r) for r in cfg["required_series"]]
    if not required or len(required)!=len(set(required)):
        raise ValueError("pass a nonempty roster without duplicate required series")
    rows=cfg["decisions"]
    stamps=[to_utc(r["time"]) for r in rows]
    splits=[r["split"] for r in rows]
    if (any(b<=a for a,b in zip(stamps,stamps[1:])) or set(splits)!=set(WINDOWS)
            or splits!=sorted(splits,key=WINDOWS.index)):
        raise ValueError("need strictly increasing decisions and contiguous train/validation/test")
    ev=list(read_events(ledger))
    windows=[dict(snapshot(ev,t,cfg["max_age_hours"],set(required)),split=s) for t,s in zip(stamps,splits)]
    return {"scope":"as-delivered two-sided quote audit; not a pricing or execution model",
            "ledger_sha256":hashlib.sha256(ledger.read_bytes()).hexdigest(),
            "plan_sha256":hashlib.sha256(plan.read_bytes()).hexdigest(),
            "coverage_by_split":{name:{"total":sum(s==name for s in splits),
                                      "complete":sum(x["split"]==name and x["complete_required"] for x in windows)}
                                 for name in WINDOWS},"windows":windows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger",type=Path);p.add_argument("plan",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=audit(a.ledger,a.plan)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
