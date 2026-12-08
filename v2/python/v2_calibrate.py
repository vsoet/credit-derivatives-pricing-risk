"""Calibrate an explicit synthetic quarterly CDS curve from validated input quotes."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from v2_book import curve, fields, number
from v2_noisy_calibration import QuarterlyCurve, Quote, fit_quotes
from v2_quote_input import to_utc, validate

METHODS={"weighted_l2":None,"huber_experimental":1.5}


def calibrate(path, config):
    fields(config,("as_of","max_age_hours","reference","source","seniority","discount","recovery",
                   "hazard_knots_years","date_to_year_fraction"),("method",))
    mode=config.get("method","weighted_l2")
    if mode not in METHODS:
        raise ValueError("Use weighted_l2 or opt in to huber_experimental")
    recovery=number(config["recovery"])
    discount=curve(config["discount"])
    knots=tuple(map(number,config["hazard_knots_years"]))
    mapped={date.fromisoformat(k):number(v) for k,v in config["date_to_year_fraction"].items()}
    if not mapped or len(set(mapped.values()))!=len(mapped):
        raise ValueError("Year-fraction map must be nonempty and one-to-one")
    sorted_map=[mapped[key] for key in sorted(mapped)]
    if sorted_map!=sorted(sorted_map):
        raise ValueError("Year-fraction map must increase with maturity date")
    snap=validate(path,to_utc(config["as_of"]),number(config["max_age_hours"]))
    target=[]
    excluded={}
    for row in snap["accepted"]:
        if any(row[k]!=config[k] for k in ("reference","source","seniority")):
            excluded[row["line"]]="outside_configured_series"
            continue
        if row["currency"]!="USD" or row["convention"]!="SYNTH_USD_QTR" or row["quote_type"]!="PAR_SPREAD_BP":
            raise ValueError("This calibrator requires USD synthetic quarterly par spread inputs")
        if row["recovery"] is not None and row["recovery"]!=recovery:
            raise ValueError("Quote recovery conflicts with external calibration recovery")
        maturity=date.fromisoformat(row["maturity"])
        if maturity not in mapped:
            raise ValueError("Missing explicit maturity mapping; no dated rounding or extrapolation")
        target.append(Quote(mapped[maturity],row["bid"],row["ask"]))
    if len(target)<len(knots):
        raise ValueError(f"Only {len(target)} eligible mapped quotes for {len(knots)} fitted segments")
    fit=fit_quotes(target,discount,recovery,knots=knots,huber_k=METHODS[mode])
    if not fit.converged or fit.weighted_jacobian_rank<len(knots):
        raise ValueError("Non-converged or underidentified calibration; curve is not emitted")
    slopes=QuarterlyCurve(knots,tuple(t.years for t in target),discount,recovery).par_bp(fit.hazards)
    return dict(reference=config["reference"],method=mode,
                hazard_curve=dict(nodes_years=knots,levels_annual=fit.hazards),recovery=recovery,
                fit=asdict(fit),quote_observations=[dict(years=q.years,bid_bp=q.bid_bp,ask_bp=q.ask_bp,
                                          fitted_par_bp=float(s)) for q,s in zip(target,slopes)],
                snapshot_as_of=snap["as_of_utc"],input_sha256=snap["input_sha256"],
                rejected=snap["rejected"],excluded_lines=excluded,
                scope="Conditional USD synthetic-quarter curve, not a dated converter. Experimental Huber is not the default.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quotes",type=Path)
    parser.add_argument("config",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        data=json.dumps(calibrate(args.quotes,json.loads(args.config.read_text(encoding="utf-8"))),
                        indent=2,allow_nan=False)+"\n"
    except (TypeError, ValueError, ArithmeticError, KeyError) as err:
        parser.exit(2,f"Invalid or unidentifiable calibration: {err}\n")
    if args.out:
        with args.out.open("x",encoding="utf-8") as stream:
            stream.write(data)
    else:
        print(data,end="")


if __name__=="__main__":
    main()
