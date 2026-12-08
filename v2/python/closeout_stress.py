"""Portfolio closeout: freeze positions and separate market from model shocks."""
from __future__ import annotations

import csv
import json
from math import exp
from pathlib import Path
from sys import argv

from cds import CalibrationError, StepCurve, bootstrap, cds_legs, quarterly
from cln_hedge import (BP, DATES, MATURITY, NOTIONAL, _baseline_quotes, audit as original,
                       default_settlement, note_legs)
from validate import DISCOUNT, RATE, RECOVERY, TENORS, quadrature


def run():
    quotes = _baseline_quotes()
    base = bootstrap(TENORS, quotes, DISCOUNT, RECOVERY)
    archived = original()
    q, c, h = (archived[k] for k in ("note_issue_coupon", "cds_fixed_coupon", "protection_notional"))
    v0, c0, cash = (archived[k] for k in ("note_initial_pv", "cds_initial_pv", "initial_cash"))
    shocks = [
        ("parallel_up_25", (25.,)*4, 0, RECOVERY, RECOVERY, True),
        ("rate_up_fixed_hazard", (0.,)*4, 100, RECOVERY, RECOVERY, False),
        ("rate_down_fixed_hazard", (0.,)*4, -100, RECOVERY, RECOVERY, False),
        ("rate_up_refit", (0.,)*4, 100, RECOVERY, RECOVERY, True),
        ("rate_down_refit", (0.,)*4, -100, RECOVERY, RECOVERY, True),
        ("settlement_recovery_up", (0.,)*4, 0, .5, RECOVERY, False),
        ("settlement_recovery_down", (0.,)*4, 0, .3, RECOVERY, False),
        ("model_recovery_up_refit", (0.,)*4, 0, RECOVERY, .5, True),
        ("model_recovery_down_refit", (0.,)*4, 0, RECOVERY, .3, True),
        ("combined_spread_and_rate", (25.,)*4, 100, RECOVERY, RECOVERY, True),
        ("inadmissible_short_end", (100.,-79.,0.,0.), 0, RECOVERY, RECOVERY, True),
    ]
    rows = []
    for name, bump, rate_bp, settle_r, fit_r, refit in shocks:
        # The market discount and the settlement recovery enter both marks.
        # A changed fit recovery changes only the hazard inference.
        r = RATE+BP*rate_bp
        discount = StepCurve((7.,), (r,))
        target_quotes = tuple(s+BP*b for s,b in zip(quotes,bump))
        row = dict(scenario=name, quote_shocks_bp=bump, rate_shock_bp=rate_bp,
                   settlement_recovery=settle_r, calibration_recovery=fit_r,
                   hazard_treatment="refit" if refit else "fixed")
        try:
            curve = bootstrap(TENORS, target_quotes, discount, fit_r) if refit else base
        except CalibrationError as exc:
            rows.append(dict(row, status="inadmissible", reason=str(exc)))
            continue
        v = note_legs(MATURITY, discount, curve).pv(q, settle_r, NOTIONAL)
        cds_position = h*cds_legs(DATES, discount, curve).buyer_pv(c, settle_r)
        note_pnl, cds_pnl = v-v0, cds_position-c0
        paired = v+cds_position+cash-(v0+c0+cash)
        a0, ad, b = quadrature(DATES, curve.nodes, curve.levels, discount.nodes, discount.levels)
        v_ref = NOTIONAL*(q*a0+discount.factor(MATURITY)*curve.factor(MATURITY)+settle_r*b)
        cds_ref = h*((1-settle_r)*b-c*(a0+ad))
        calibration_error = max(abs(cds_legs(quarterly(t), discount, curve).buyer_pv(s,fit_r))
                                for t,s in zip(TENORS,target_quotes)) if refit else None
        rows.append(dict(row, status="priced", fitted_hazards=curve.levels,
                         repricing_max_abs_pv_per_unit=calibration_error,
                         note_pnl=note_pnl, cds_pnl=cds_pnl, hedged_pnl=paired,
                         reconciliation_error=paired-note_pnl-cds_pnl,
                         absolute_move_reduction=abs(note_pnl)-abs(paired),
                         hedge_increased_loss=paired<min(0.,note_pnl),
                         independent_mark_max_abs_error=float(max(abs(v-v_ref),abs(cds_position-cds_ref)))))

    by_name = {row["scenario"]:row for row in rows}
    pnl_keys = ("note_pnl","cds_pnl","hedged_pnl")
    interaction = {k:by_name["combined_spread_and_rate"][k]
                      -by_name["parallel_up_25"][k]-by_name["rate_up_refit"][k] for k in pnl_keys}

    event_rows = []
    for t in (0., .125):
        dates = tuple(x-t for x in DATES)
        rate = StepCurve((7.-t,), (RATE,))
        hazard = StepCurve(tuple(x-t for x in TENORS), base.levels)
        legs = cds_legs(dates, rate, hazard)
        f1 = rate.factor(dates[0])*hazard.factor(dates[0])
        first_b = cds_legs(dates[:1], rate, hazard).discounted_default
        # Conditional live dirty mark just before settlement; valuation moves,
        # but the original coupon period still starts at time zero.
        full_a0 = legs.scheduled_annuity+t*f1
        full_ad = legs.default_annuity+t*first_b
        v = NOTIONAL*(q*full_a0+rate.factor(dates[-1])*hazard.factor(dates[-1])
                      +RECOVERY*legs.discounted_default)
        cds_pos = h*((1-RECOVERY)*legs.discounted_default-c*(full_a0+full_ad))
        # Independent cash-flow quadrature on the shortened schedule. The first
        # default integral uses its own constant-intensity closed form.
        a0, ad, b = quadrature(dates,hazard.nodes,hazard.levels,rate.nodes,rate.levels)
        k = RATE+hazard.levels[0]
        bfirst_ref = hazard.levels[0]*(1-exp(-k*dates[0]))/k
        v_ref = NOTIONAL*(q*(a0+t*f1)+rate.factor(dates[-1])*hazard.factor(dates[-1])+RECOVERY*b)
        c_ref = h*((1-RECOVERY)*b-c*(a0+ad+t*(f1+bfirst_ref)))
        recovery, protection, accrued = default_settlement(t,c,h)
        note_pnl, cds_pnl = recovery-v, protection+accrued-cds_pos
        p = (recovery+protection+accrued)-(v+cds_pos)
        event_rows.append(dict(event="default_0_plus" if t==0 else "default_mid_first_quarter",
                               time_years=t, predefault_note_dirty=v, predefault_cds_dirty=cds_pos,
                               note_recovery=recovery, cds_protection=protection, cds_accrued=accrued,
                               net_cash_settlement=recovery+protection+accrued,
                               note_pnl=note_pnl, cds_pnl=cds_pnl, hedged_pnl=p,
                               hedge_increased_loss=p<min(0.,note_pnl),
                               reconciliation_error=p-note_pnl-cds_pnl,
                               independent_mark_max_abs_error=float(max(abs(v-v_ref),abs(cds_pos-c_ref)))))
    priced = [x for x in rows if x["status"]=="priced"]
    errors = priced+event_rows
    flat = DISCOUNT.factor(MATURITY)
    baseline = dict(notional_usd=NOTIONAL, maturity_years=MATURITY, rate=RATE,
                    discount_factor_5y=flat, recovery=RECOVERY, quote_tenors_years=TENORS,
                    quote_bp=[s/BP for s in quotes], calibrated_hazards=base.levels,
                    issuer_and_cds_counterparty="assumed default-free",
                    note_coupon=q, cds_coupon=c, protection_notional=h,
                    note_initial_pv=v0, cds_initial_pv=c0, equalizing_cash=cash)
    gates = dict(
        original_validation_passes=all(archived["gates"].values()),
        exactly_one_inadmissible=len(rows)-len(priced)==1 and by_name["inadmissible_short_end"]["status"]=="inadmissible",
        every_refit_reprices=max(x["repricing_max_abs_pv_per_unit"] for x in priced
                                if x["repricing_max_abs_pv_per_unit"] is not None)<1e-10,
        every_row_reconciles=max(abs(x["reconciliation_error"]) for x in errors)<1e-7,
        independent_cashflow_marks=max(x["independent_mark_max_abs_error"] for x in errors)<1e-7,
        zero_time_mark_matches=abs(event_rows[0]["hedged_pnl"]-archived["immediate_default"]["hedged_pnl"])<1e-7,
        midperiod_accrual_hand_check=abs(event_rows[1]["cds_accrued"]+h*c/8)<1e-9,
        combined_interaction_reconciles=abs(interaction["hedged_pnl"]-interaction["note_pnl"]
                                            -interaction["cds_pnl"])<1e-7,
    )
    return dict(scope="Synthetic USD; instantaneous shocks and a separate live-to-default mark comparison.",
                baseline=baseline, market_and_model_stresses=rows, defaults=event_rows,
                combined_minus_sum_of_standalone=interaction,
                original_bucket_sensitivities=archived["bucket_sensitivities"],
                original_parallel_halving_ratios=archived["residual_halving_ratios"],
                original_spread_scenarios=archived["scenario_pnl"],
                gates={key:bool(val) for key,val in gates.items()})


if __name__=="__main__":
    report=run()
    if not all(report["gates"].values()):
        raise SystemExit(f"Closeout gates failed: {report['gates']}")
    payload=json.dumps(report,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        dest=Path(argv[1])
        dest.write_text(payload,encoding="utf-8")
        rows=report["market_and_model_stresses"]+report["defaults"]
        fields=list(dict.fromkeys(key for row in rows for key in row))
        with dest.with_name("closeout_stresses.csv").open("w",encoding="utf-8",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    else:
        print(payload,end="")
