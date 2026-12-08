"""Join as-delivered CDS quotes and a separately delivered USD OIS discount curve."""
from __future__ import annotations

import argparse
from bisect import bisect_left
from datetime import date, timedelta
import hashlib
import json
from math import exp, isfinite, log
from pathlib import Path

from v2_asof_ledger import audit as quote_audit, series, to_utc

KIND="USD_SOFR_OIS_DISCOUNT_FACTOR"


def prepare(raw):
    for row in raw:
        # Availability is required even if the payload is malformed.
        yield to_utc(row["available_at"]),row


def curve_for(events, decision, source, age_hours, targets):
    """Select latest observed eligible complete curve, never reverting across bad snapshots."""
    if not isfinite(age_hours) or not 0<=age_hours<=8760:
        raise ValueError("invalid curve age")
    ready=[]
    for received,row in events:
        if received>decision or row["source"]!=source:
            continue
        try:
            obs=to_utc(row["observed_at"])
        except ValueError:
            return {"status":"invalid_curve_observation_timestamp"}
        if obs>received:
            return {"status":"curve_observed_after_delivery"}
        ready.append((obs,received,row))
    if not ready:
        return {"status":"curve_not_delivered"}
    newest=max(x[0] for x in ready)
    latest=[x for x in ready if x[0]==newest]
    if len(latest)!=1:
        return {"status":"ambiguous_curve_observation"}
    observed,received,row=latest[0]
    base={"curve_id":row.get("curve_id"),"observed_at":observed.isoformat(),"available_at":received.isoformat()}
    if (decision-observed).total_seconds()>age_hours*3600:
        return dict(base,status="stale_curve")
    if (row.get("kind")!=KIND or row.get("unit")!="ratio"
            or row.get("quality") not in ("synthetic","observed","indicative")
            or not isinstance(row.get("curve_id"),str) or not row["curve_id"].strip()):
        return dict(base,status="unsupported_curve_metadata")
    try:
        anchor=date.fromisoformat(row["valuation_date"])
        pillars=[(date.fromisoformat(x["date"]),x["df"]) for x in row["pillars"]]
        if (len(pillars)<2 or pillars[0]!=(anchor,1.)
                or any(type(v) not in (int,float) or not isfinite(v) or v<=0 for _,v in pillars)
                or any(b[0]<=a[0] for a,b in zip(pillars,pillars[1:]))):
            raise ValueError("invalid pillars")
    except (KeyError,TypeError,ValueError):
        return dict(base,status="invalid_curve_pillars")
    if anchor!=decision.date():
        return dict(base,status="curve_anchor_not_decision_utc_date")
    if not targets or min(targets)<anchor or max(targets)>pillars[-1][0]:
        return dict(base,status="curve_does_not_cover_required_dates",
                    last_pillar=pillars[-1][0].isoformat())
    dates=[p[0] for p in pillars]
    def df(t):
        i=bisect_left(dates,t)
        if dates[i]==t:
            return pillars[i][1]
        lo,dl=pillars[i-1]
        hi,dh=pillars[i]
        weight=(t-lo).days/(hi-lo).days
        return exp((1-weight)*log(dl)+weight*log(dh))
    return dict(base,status="ready",last_pillar=dates[-1].isoformat(),
                discount_factors={t.isoformat():df(t) for t in sorted(set(targets))})


def audit(ledger, plan, curves):
    qa=quote_audit(ledger,plan)
    cfg=json.loads(plan.read_text(encoding="utf-8"))
    c=json.loads(curves.read_text(encoding="utf-8"))
    rows=list(prepare(c["curves"]))
    required={series(r) for r in cfg["required_series"]}
    if any(k[1]!="USD" for k in required):
        raise ValueError("this discount gate only handles USD series")
    lag=c["required_buffer_calendar_days"]
    if type(lag) is not int or not 0<=lag<=30:
        raise ValueError("choose an explicit 0 to 30 calendar-day coverage buffer")
    dates=[date.fromisoformat(k[3])+timedelta(days=lag) for k in required]
    windows=[]
    for window in qa["windows"]:
        decision=to_utc(window["decision_utc"])
        cur=curve_for(rows,decision,c["curve_source"],c["max_curve_age_hours"],dates)
        paired=window["complete_required"] and cur["status"]=="ready"
        windows.append({"decision_utc":window["decision_utc"],"split":window["split"],
                        "quotes_complete":window["complete_required"],
                        "required_quote_ids":sorted(q["quote_id"] for q in window["selected"]
                                                    if tuple(q["series"]) in required),
                        "curve":cur,"paired_inputs_ready":paired})
    return {"scope":"matched intake/coverage only; no calibrated price, execution or profitability claim",
            "quote_ledger_sha256":qa["ledger_sha256"],"decision_plan_sha256":qa["plan_sha256"],
            "discount_source_sha256":hashlib.sha256(curves.read_bytes()).hexdigest(),
            "coverage_buffer_calendar_days":lag,"windows":windows,
            "paired_ready":sum(w["paired_inputs_ready"] for w in windows)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger",type=Path);p.add_argument("plan",type=Path)
    p.add_argument("curves",type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    report=audit(a.ledger,a.plan,a.curves)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
