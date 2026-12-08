"""V2 synthetic multi-name portfolio; same-time USD PV and stress P&L."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from math import exp, fsum, isfinite
from pathlib import Path
from sys import argv

from cds import CalibrationError, StepCurve, bootstrap, cds_legs, quarterly
from cln_hedge import note_legs
from validate import quadrature

BP = 1e-4
RATE_NODES = (1., 3., 5., 7.)
BASE_RATES = (.027, .031, .035, .039)
QUOTE_NODES = (1., 3., 5., 7.)
RATE = StepCurve(RATE_NODES, BASE_RATES)
RECOVERY = {"Aster": .4, "Birch": .25}
TRUE_HAZARD = {"Aster": (.01, .015, .02, .025), "Birch": (.021, .027, .035, .042)}
TOL = 1e-7


@dataclass(frozen=True)
class Position:
    label: str
    kind: str
    maturity: float
    amount: float
    reference: str | None = None
    coupon: float = 0.

    def __post_init__(self):
        if self.kind not in ("CLN","CDS","ZCB"):
            raise ValueError("Unknown instrument.")
        if not isfinite(self.maturity) or self.maturity <= 0. or not isfinite(self.amount):
            raise ValueError("Invalid maturity or signed notional.")
        if not isfinite(self.coupon) or self.coupon < 0.:
            raise ValueError("Invalid coupon.")
        if self.kind == "ZCB":
            if self.reference is not None or self.coupon != 0.:
                raise ValueError("Risk-free zero coupon bond has no reference or coupon.")
        elif self.reference not in RECOVERY:
            raise ValueError("CLN and CDS require a fixture reference.")


def fixture_quotes():
    out = {}
    for name, h in TRUE_HAZARD.items():
        norm = []
        for tenor in QUOTE_NODES:
            a0, ad, b = quadrature(quarterly(tenor), QUOTE_NODES, h, RATE_NODES, BASE_RATES)
            norm.append(float((1-RECOVERY[name])*b/(a0+ad)))
        out[name] = tuple(norm)
    return out


def marks(positions, rate, hazards, defaulted=None):
    if defaulted is not None and defaulted not in hazards:
        raise ValueError("Unknown default reference.")
    out = {}
    for p in positions:
        if p.label in out:
            raise ValueError("Duplicate position label.")
        if p.kind == "ZCB":
            value = rate.factor(p.maturity)
        elif p.reference == defaulted:
            # Covered reference credit event at 0+, before anything accrues.
            r = RECOVERY[p.reference]
            value = r if p.kind == "CLN" else 1-r
        elif p.kind == "CLN":
            value = note_legs(p.maturity,rate,hazards[p.reference]).pv(p.coupon,RECOVERY[p.reference])
        else:
            value = cds_legs(quarterly(p.maturity),rate,hazards[p.reference]).buyer_pv(
                p.coupon,RECOVERY[p.reference])
        out[p.label] = p.amount*value
    return out


def independent_mark(p, rate, hazards, defaulted):
    if p.kind == "ZCB":
        starts = (0.,)+rate.nodes[:-1]
        discount = exp(-sum(r*max(0.,min(p.maturity,b)-a)
                            for a,b,r in zip(starts, rate.nodes,rate.levels)))
        return p.amount*discount
    r = RECOVERY[p.reference]
    if p.reference == defaulted:
        return p.amount*(r if p.kind=="CLN" else 1-r)
    h = hazards[p.reference]
    a0, ad, b = quadrature(quarterly(p.maturity),h.nodes,h.levels,rate.nodes,rate.levels)
    if p.kind=="CDS":
        return float(p.amount*((1-r)*b-p.coupon*(a0+ad)))
    def integrated(curve):
        return sum(x*max(0.,min(p.maturity,u)-l) for l,u,x in
                   zip((0.,)+curve.nodes[:-1],curve.nodes,curve.levels))
    terminal = exp(-integrated(h)-integrated(rate))
    return float(p.amount*(p.coupon*a0+terminal+r*b))


def audit():
    quotes = fixture_quotes()
    fitted = {n: bootstrap(QUOTE_NODES, q,RATE,RECOVERY[n]) for n,q in quotes.items()}
    positions = [
        Position("aster_cln_5y","CLN",5.,1_000_000.,"Aster",
                 note_legs(5.,RATE,fitted["Aster"]).par_coupon(RECOVERY["Aster"])),
        Position("birch_cln_3y","CLN",3.,650_000.,"Birch",
                 note_legs(3.,RATE,fitted["Birch"]).par_coupon(RECOVERY["Birch"])),
        Position("aster_buy_cds_5y","CDS",5.,1_000_000.,"Aster",quotes["Aster"][2]),
        Position("birch_buy_cds_5y","CDS",5.,525_000.,"Birch",quotes["Birch"][2]),
        Position("birch_sell_cds_1y","CDS",1.,-80_000.,"Birch",quotes["Birch"][0]),
        Position("usd_zcb_short_4y","ZCB",4.,-400_000.),
    ]
    # The CDS overlays are deliberate illustrative notionals, not optimized trades.
    v0 = marks(positions,RATE,fitted)
    note_ids = [p.label for p in positions if p.kind=="CLN"]
    cds_ids = [p.label for p in positions if p.kind=="CDS"]
    rates_ids = [p.label for p in positions if p.kind=="ZCB"]
    note_initial = fsum(v0[k] for k in note_ids)
    cds_initial = fsum(v0[k] for k in cds_ids)
    zcb_initial = fsum(v0[k] for k in rates_ids)
    cash_credit, cash_full = -cds_initial, -(cds_initial+zcb_initial)
    zero = (0.,)*4
    parallel = (25.,)*4
    scenarios = [(f"forward_bucket_{s:g}y_up_1bp",tuple(float(i==j) for i in range(4)),{},False,None)
                 for j,s in enumerate(RATE_NODES)]
    scenarios += [
        ("rates_up_100bp_fixed_hazard",(100.,)*4,{},False,None),
        ("rates_up_100bp_refit",(100.,)*4,{},True,None),
        ("aster_widen_25bp",zero,{"Aster":parallel},True,None),
        ("birch_widen_25bp",zero,{"Birch":parallel},True,None),
        ("birch_steepener",zero,{"Birch":(-10.,0.,15.,25.)},True,None),
        ("rates_and_both_widen",(100.,)*4,{"Aster":parallel,"Birch":parallel},True,None),
        ("aster_immediate_default",zero,{},False,"Aster"),
        ("birch_immediate_default",zero,{},False,"Birch"),
        ("inadmissible_aster_quotes",zero,{"Aster":(110.,-75.,0.,0.)},True,None),
    ]
    details = []
    for label, bump, shock, refit, defaulted in scenarios:
        rate = StepCurve(RATE_NODES, tuple(r+bp*BP for r,bp in zip(BASE_RATES,bump)))
        q_curves = {n:tuple(x+b*BP for x,b in zip(q,shock.get(n,zero))) for n,q in quotes.items()}
        try:
            h_curves = {n: bootstrap(QUOTE_NODES,q,rate,RECOVERY[n]) for n,q in q_curves.items()} if refit else fitted
        except CalibrationError as err:
            details.append(dict(scenario=label,status="inadmissible",reason=str(err),forward_bumps_bp=bump,quote_bumps_bp=shock))
            continue
        vals = marks(positions,rate,h_curves,defaulted)
        line_pnl = {k: vals[k]-v0[k] for k in vals}
        note = fsum(line_pnl[k] for k in note_ids)
        overlay = fsum(line_pnl[k] for k in cds_ids)
        rates = fsum(line_pnl[k] for k in rates_ids)
        credit_pnl = fsum(vals[k] for k in note_ids+cds_ids)+cash_credit-note_initial
        full = fsum(vals.values())+cash_full-note_initial
        oracle_error = max(abs(vals[p.label]-independent_mark(p,rate,h_curves,defaulted)) for p in positions)
        q_err = (max(abs(cds_legs(quarterly(t),rate,h_curves[n]).buyer_pv(s,RECOVERY[n]))
                    for n,q in q_curves.items() for t,s in zip(QUOTE_NODES,q)) if refit else None)
        details.append(dict(scenario=label,status="priced",forward_bumps_bp=bump,quote_bumps_bp=shock,
                            treatment="refit" if refit else "fixed_hazard",
                            defaulted_reference=defaulted,position_pv=vals,position_pnl=line_pnl,
                            cln_pnl=note,cds_overlay_pnl=overlay,rates_overlay_pnl=rates,
                            cln_plus_cds_pnl=credit_pnl,full_pnl=full,
                            hedge_increases_loss=full<min(0.,note)-TOL,
                            reconciliation_error=max(abs(credit_pnl-note-overlay),abs(full-note-overlay-rates)),
                            crosscheck_max_pv_error_usd=oracle_error,refit_max_unit_pv_error=q_err))
    out = {x["scenario"]:x for x in details}
    priced = [x for x in details if x["status"]=="priced"]
    dzcb = v0[positions[-1].label]*(exp(-BP*(4.-3.))-1)
    gates = {
        "frozen_portfolios_equal_initial_capital":
            abs(note_initial+cds_initial+cash_credit-note_initial)<TOL and
            abs(note_initial+cds_initial+zcb_initial+cash_full-note_initial)<TOL,
        "all_rows_reconcile":max(x["reconciliation_error"] for x in priced)<TOL,
        "independent_quadrature_prices":max(x["crosscheck_max_pv_error_usd"] for x in priced)<TOL,
        "refit_quotes_reprice":max(x["refit_max_unit_pv_error"] for x in priced
                                  if x["refit_max_unit_pv_error"] is not None)<1e-10,
        "rate_bucket_zcb_oracle":
            abs(out["forward_bucket_5y_up_1bp"]["rates_overlay_pnl"]-dzcb)<TOL and
            abs(out["forward_bucket_7y_up_1bp"]["full_pnl"])<TOL,
        "name_isolation":
            max(abs(out["aster_widen_25bp"]["position_pnl"][p.label])
                for p in positions if p.reference!="Aster")<TOL and
            max(abs(out["birch_immediate_default"]["position_pnl"][p.label])
                for p in positions if p.reference!="Birch")<TOL,
        "one_for_one_reference_jump":
            abs(out["aster_immediate_default"]["full_pnl"])<TOL,
        "one_infeasible_quote_stress_retained":
            len(details)-len(priced)==1 and out["inadmissible_aster_quotes"]["status"]=="inadmissible",
    }
    return dict(scope="Synthetic USD; zero-time spot-date PV, fixed positions and settlement at par recovery.",
                forward_rate_bucket_ends_year=RATE_NODES,base_forwards_decimal=BASE_RATES,
                quote_tenors_year=QUOTE_NODES,quote_inputs_decimal=quotes,reference_recovery=RECOVERY,
                fitted_hazard_decimal={n:h.levels for n,h in fitted.items()},
                positions=[p.__dict__ for p in positions],base_position_pv=v0,
                initial_note_assets=note_initial,cash_offset_credit=cash_credit,cash_offset_full=cash_full,
                scenarios=details,gates={k:bool(v) for k,v in gates.items()})


if __name__=="__main__":
    result = audit()
    if not all(result["gates"].values()):
        raise SystemExit(f"Failed V2 portfolio gates: {result['gates']}")
    payload=json.dumps(result,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        path=Path(argv[1])
        path.write_text(payload,encoding="utf-8")
        rows = []
        for sc in result["scenarios"]:
            for part,pnl in sc.get("position_pnl",{}).items():
                rows.append(dict(scenario=sc["scenario"],position=part,pv_usd=sc["position_pv"][part],pnl_usd=pnl))
        with path.with_name("v2_portfolio_positions.csv").open("w",encoding="utf-8",newline="") as fh:
            w=csv.DictWriter(fh,fieldnames=("scenario","position","pv_usd","pnl_usd"))
            w.writeheader()
            w.writerows(rows)
    else:
        print(payload,end="")
