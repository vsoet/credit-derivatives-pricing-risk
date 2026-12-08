"""Validate and select as-of credit quote snapshots; never fill missing quotes."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import date, datetime, timezone
from math import isfinite
from pathlib import Path

FIELDS = ("as_of", "reference", "currency", "seniority", "maturity",
          "quote_type", "convention", "bid", "ask", "recovery", "source", "quality")
QUOTE_TYPES = {"PAR_SPREAD_BP", "CONVENTIONAL_SPREAD_BP", "CLEAN_UPFRONT_PCT"}
QUALITY = {"observed", "indicative", "synthetic"}


def to_utc(text):
    stamp = datetime.fromisoformat(text)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("timestamp_needs_offset")
    return stamp.astimezone(timezone.utc)


def parse_row(row, asof, age_limit):
    if None in row or any(value is None for value in row.values()):
        raise ValueError("column_count")
    row = {field: row[field].strip() for field in FIELDS}
    try:
        t = to_utc(row["as_of"])
    except ValueError as e:
        raise ValueError("invalid_or_naive_timestamp") from e
    if t > asof:
        raise ValueError("future_timestamp")
    if (asof-t).total_seconds()>age_limit:
        raise ValueError("stale_timestamp")
    try:
        maturity = date.fromisoformat(row["maturity"])
    except ValueError as e:
        raise ValueError("invalid_maturity") from e
    if maturity <= asof.date():
        raise ValueError("matured_instrument")
    for name in ("reference","seniority","convention","source"):
        if not row[name]:
            raise ValueError(f"missing_{name}")
    if len(row["currency"]) != 3 or not row["currency"].isascii() or not row["currency"].isalpha():
        raise ValueError("invalid_currency")
    row["currency"]=row["currency"].upper()
    if row["quote_type"] not in QUOTE_TYPES:
        raise ValueError("unsupported_quote_type")
    if row["quality"] not in QUALITY:
        raise ValueError("unsupported_quality")
    if not row["bid"] or not row["ask"]:
        raise ValueError("missing_bid_or_ask")
    try:
        bid, ask = float(row["bid"]), float(row["ask"])
        rec = float(row["recovery"]) if row["recovery"] else None
    except ValueError as e:
        raise ValueError("invalid_number") from e
    if not isfinite(bid) or not isfinite(ask):
        raise ValueError("nonfinite_quote")
    if ask < bid:
        raise ValueError("crossed_market")
    if row["quote_type"] != "CLEAN_UPFRONT_PCT" and bid < 0:
        raise ValueError("negative_spread")
    if rec is not None and not (0 <= rec < 1):
        raise ValueError("invalid_recovery")
    key=tuple(row[k] for k in ("reference","currency","seniority","maturity",
                              "quote_type","convention","source"))
    return key, t, dict(row, as_of=t.isoformat(), bid=bid, ask=ask,
                        mid=bid/2+ask/2, half_width=ask/2-bid/2,
                        recovery=rec, maturity=maturity.isoformat())


def validate(input_path, asof, max_age_hours):
    if not isfinite(max_age_hours) or not (0 <= max_age_hours <= 365*24):
        raise ValueError("max_age_hours must be between 0 and 8760")
    valid, rejected = [], []
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
        reader=csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("unexpected schema; use the exact documented header")
        for row in reader:
            n=reader.line_num
            try:
                valid.append((*parse_row(row,asof,max_age_hours*3600),n))
            except ValueError as e:
                rejected.append({"line":n,"reason":str(e)})
    counts=Counter((key,stamp) for key,stamp,_,_ in valid)
    # If the newest time for a series is ambiguous, reject that series rather than
    # fall back silently to an older price. Independent vendors remain separate.
    newest={}
    for key,stamp,_,_ in valid:
        if key not in newest or stamp>newest[key]:
            newest[key]=stamp
    accepted=[]
    for key,stamp,row,n in valid:
        if counts[(key,stamp)]>1:
            rejected.append({"line":n,"reason":"ambiguous_duplicate_timestamp"})
        elif stamp != newest[key]:
            rejected.append({"line":n,"reason":"superseded_timestamp"})
        else:
            accepted.append(dict(row,line=n))
    return dict(as_of_utc=asof.isoformat(), max_age_hours=max_age_hours,
                input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),
                row_count=len(valid)+sum(1 for x in rejected if x["reason"] not in
                                         {"superseded_timestamp","ambiguous_duplicate_timestamp"}),
                accepted=accepted, rejected=sorted(rejected,key=lambda x:x["line"]),
                reason_counts=dict(sorted(Counter(x["reason"] for x in rejected).items())))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("csv",type=Path)
    cli.add_argument("--as-of",required=True,type=to_utc)
    cli.add_argument("--max-age-hours",required=True,type=float)
    cli.add_argument("--out",type=Path)
    a=cli.parse_args()
    report=validate(a.csv,a.as_of,a.max_age_hours)
    payload=json.dumps(report,indent=2,allow_nan=False)+"\n"
    if a.out:
        with a.out.open("x",encoding="utf-8") as stream:
            stream.write(payload)
    else:
        print(payload,end="")
    if not report["accepted"]:
        raise SystemExit("No eligible quotes; see the validation report.")


if __name__=="__main__":
    main()
