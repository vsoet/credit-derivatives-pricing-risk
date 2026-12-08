"""End-to-end V2 synthetic integration at fixed quarterly year fractions."""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from datetime import date
from math import fsum
from pathlib import Path

from cds import StepCurve, cds_legs, quarterly
from v2_noisy_calibration import Quote, QuarterlyCurve, fit_quotes
from v2_portfolio import (RATE, RATE_NODES, BASE_RATES, QUOTE_NODES, RECOVERY, TRUE_HAZARD,
                          Position, audit as portfolio_audit, marks)
from v2_quote_input import FIELDS, to_utc, validate
from validate import quadrature

AS_OF = to_utc("2026-12-20T12:00:00Z")
FIXTURE_TIME = "2026-12-20T10:00:00Z"
TENORS = (1., 2., 3., 4., 5., 6., 7.)
WIDTHS = (4., 5., 4., 5., 6., 7., 8.)
PERTURBATIONS = {"Aster": (.8, -.6, 1.2, 28., -.8, 1., -1.5),
                 "Birch": (-1.2, -35., 1.4, -1.5, .6, -1.8, 2.)}


def exact_tenor(day, valuation=AS_OF.date()):
    # Explicit scope: annual synthetic anniversaries only. Do not approximate
    # actual dated CDS trade, schedule, protection or accrual conventions here.
    if (day.month,day.day)!=(valuation.month,valuation.day):
        raise ValueError("Demo supports only synthetic whole-year anniversaries")
    t=float(day.year-valuation.year)
    if t not in TENORS:
        raise ValueError("Tenor outside the synthetic demo")
    return t


def write_fixture(file):
    with file.open("x",newline="",encoding="utf-8") as stream:
        w=csv.writer(stream)
        w.writerow(FIELDS)
        for ref,levels in TRUE_HAZARD.items():
            for t,width,noise in zip(TENORS, WIDTHS, PERTURBATIONS[ref]):
                a,ad,b=quadrature(quarterly(t),QUOTE_NODES,levels,RATE_NODES,BASE_RATES)
                mid=1e4*(1-RECOVERY[ref])*b/(a+ad)+noise
                maturity=date(AS_OF.year+int(t),AS_OF.month,AS_OF.day).isoformat()
                w.writerow((FIXTURE_TIME,ref,"USD","SENIOR",maturity,"PAR_SPREAD_BP",
                            "SYNTH_USD_QTR",f"{mid-width/2:.9f}",f"{mid+width/2:.9f}",
                            RECOVERY[ref],"independent_synthetic_quadrature","synthetic"))
        # Realistic reject: would be a materially different same-tenor input
        # if accepted, but its timestamp is beyond the as-of boundary.
        w.writerow(("2026-12-20T13:00:00Z","Aster","USD","SENIOR","2031-12-20",
                    "PAR_SPREAD_BP","SYNTH_USD_QTR",5,6,.4,"independent_synthetic_quadrature","synthetic"))


def group_quotes(snapshot):
    grouped={name:[] for name in RECOVERY}
    for row in snapshot["accepted"]:
        ref=row["reference"]
        if (ref not in RECOVERY or row["currency"]!="USD" or row["seniority"]!="SENIOR"
                or row["quote_type"]!="PAR_SPREAD_BP" or row["convention"]!="SYNTH_USD_QTR"):
            raise ValueError("Snapshot quote cannot be marked by this synthetic model")
        if row["recovery"]!=RECOVERY[ref]:
            raise ValueError("Quote recovery differs from explicit book assumption")
        grouped[ref].append(Quote(exact_tenor(date.fromisoformat(row["maturity"])),
                                  row["bid"],row["ask"]))
    if any(len(set(q.years for q in qs))<len(QUOTE_NODES) for qs in grouped.values()):
        raise ValueError("Insufficient quote coverage for at least one required reference")
    return grouped


def run(csv_path):
    snapshot=validate(csv_path,AS_OF,4.)
    grouped=group_quotes(snapshot)
    frozen=[Position(**p) for p in portfolio_audit()["positions"]]
    known_curves={name:StepCurve(QUOTE_NODES,levels) for name,levels in TRUE_HAZARD.items()}
    known=marks(frozen,RATE,known_curves)
    rows={}
    for label,k in (("huber",1.5),("width_weighted_l2",None)):
        curves={}
        fits={}
        for ref,qs in grouped.items():
            fit=fit_quotes(qs,RATE,RECOVERY[ref],knots=QUOTE_NODES,huber_k=k)
            if not fit.converged or fit.weighted_jacobian_rank<len(QUOTE_NODES):
                raise ValueError(f"{label} {ref}: fit convergence or identification gate failed")
            curves[ref]=StepCurve(QUOTE_NODES,fit.hazards)
            fits[ref]=asdict(fit)
        value=marks(frozen,RATE,curves)
        absolute={name:abs(mark-known[name]) for name,mark in value.items()}
        rows[label]=dict(fits=fits,portfolio_value=fsum(value.values()),
                         positions=value,absolute_position_errors=absolute,
                         gross_absolute_position_error=fsum(absolute.values()),
                         signed_net_book_error=fsum(value[name]-known[name] for name in value))
    oracle_error=max(abs(p-b) for ref,levels in TRUE_HAZARD.items()
        for p,b in zip(QuarterlyCurve(QUOTE_NODES,TENORS,RATE,RECOVERY[ref]).par_bp(levels),
                       [cds_legs(quarterly(t),RATE,known_curves[ref]).par_spread(RECOVERY[ref])*1e4
                        for t in TENORS]))
    if oracle_error>1e-10:
        raise ArithmeticError("Non-flat CDS engine disagrees with reference legs")
    return dict(scope="Frozen synthetic book, no vendor data or commercial performance claim.",
                as_of_utc=AS_OF.isoformat(), quote_snapshot=snapshot,
                deterministic_input_noise_bp=PERTURBATIONS, risk_free_forwards=BASE_RATES,
                rate_nodes=RATE_NODES, known_truth_positions=known,
                fits_by_method=rows, nonflat_par_engine_max_error_bp=float(oracle_error))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path,help="new output directory")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    fixture=args.out/"v2_integration_quotes.csv"
    write_fixture(fixture)
    result=run(fixture)
    (args.out/"v2_integration.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
