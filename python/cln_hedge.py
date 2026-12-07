"""Steps 5–6: synthetic note valuation and fixed, paired CDS hedge scenarios."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from math import exp, expm1, isfinite
from pathlib import Path
from sys import argv

from cds import CalibrationError, StepCurve, bootstrap, cds_legs, quarterly
from validate import (DISCOUNT, RECOVERY, TENORS, TRUE_HAZARDS, RATE,
                      flat_closed, quadrature)

NOTIONAL = 1_000_000.0
MATURITY = 5.0
BP = 1e-4
DATES = quarterly(MATURITY)


@dataclass(frozen=True)
class NoteLegs:
    survival_annuity: float
    surviving_principal: float
    discounted_default_probability: float

    def pv(self, coupon: float, recovery: float, notional: float = 1.0) -> float:
        return notional * (coupon * self.survival_annuity + self.surviving_principal
                           + recovery * self.discounted_default_probability)

    def par_coupon(self, recovery: float) -> float:
        return (1 - self.surviving_principal
                - recovery * self.discounted_default_probability) / self.survival_annuity


def note_legs(maturity: float, rate: StepCurve, hazard: StepCurve) -> NoteLegs:
    legs = cds_legs(quarterly(maturity), rate, hazard)
    return NoteLegs(legs.scheduled_annuity, rate.factor(maturity) * hazard.factor(maturity),
                    legs.discounted_default)


def default_settlement(accrued_years, fixed_cds_coupon, hedge_notional):
    """Undiscounted contract cash on default, exclusive of any earlier coupons."""
    if not isfinite(accrued_years) or not 0 <= accrued_years <= .25:
        raise ValueError("Accrued time must be within the covered quarter.")
    cds_protection = hedge_notional * (1 - RECOVERY)
    cds_accrual = -hedge_notional * fixed_cds_coupon * accrued_years
    return NOTIONAL * RECOVERY, cds_protection, cds_accrual


def _baseline_quotes():
    quotes = []
    for t in TENORS:
        a0, ad, b = quadrature(quarterly(t), TENORS, TRUE_HAZARDS)
        quotes.append(float((1 - RECOVERY) * b / (a0 + ad)))
    return tuple(quotes)


def audit():
    quotes = _baseline_quotes()
    base = bootstrap(TENORS, quotes, DISCOUNT, RECOVERY)
    note = note_legs(MATURITY, DISCOUNT, base)
    fixed_q = note.par_coupon(RECOVERY)
    fixed_c = quotes[2]
    base_v = note.pv(fixed_q, RECOVERY, NOTIONAL)
    base_c = cds_legs(DATES, DISCOUNT, base).buyer_pv(fixed_c, RECOVERY)

    def scenario(shock_bp):
        curve = bootstrap(TENORS, [q + b * BP for q, b in zip(quotes, shock_bp)],
                          DISCOUNT, RECOVERY)
        v = note_legs(MATURITY, DISCOUNT, curve).pv(fixed_q, RECOVERY, NOTIONAL)
        c = cds_legs(DATES, DISCOUNT, curve).buyer_pv(fixed_c, RECOVERY)
        return v, c

    def sensitivity(direction, bump):
        up = scenario(tuple(bump * d for d in direction))
        down = scenario(tuple(-bump * d for d in direction))
        # Dollars per bp of the specified quote direction; CDS is per dollar notional.
        return tuple((u - d) / (2 * bump) for u, d in zip(up, down))

    sizes = []
    for bump in (1., .5, .25):
        dv, dc = sensitivity((1.,) * 4, bump)
        if dc <= 0 or dv >= 0:
            raise ArithmeticError("Unexpected sign or singular hedge sensitivity")
        sizes.append(dict(bump_bp=bump, note_pv_per_bp=dv, cds_pv_per_bp_per_notional=dc,
                          protection_notional=-dv / dc))
    h = sizes[-1]["protection_notional"]
    cash = -h * base_c
    bucket = []
    for i, t in enumerate(TENORS):
        dv, dc = sensitivity(tuple(float(j == i) for j in range(4)), .25)
        bucket.append(dict(tenor_years=t, note_usd_per_bp=dv,
                           hedge_usd_per_bp=h * dc, net_usd_per_bp=dv + h * dc))

    shocks = [(f"parallel_{s:+g}bp", (s,) * 4)
              for s in (-50., -25., -10., -1., -.5, -.25, -.125,
                        .125, .25, .5, 1., 10., 25., 50.)]
    shocks += [("steepener", (-15., -5., 10., 20.)), ("flattener", (15., 5., -10., -20.)),
               ("curvature", (10., -15., -10., 20.)), ("seven_year_only", (0., 0., 0., 25.)),
               ("inadmissible_short_end", (100., -79., 0., 0.))]
    paired = []
    for label, shock in shocks:
        try:
            v, c = scenario(shock)
        except CalibrationError as e:
            paired.append(dict(label=label, shock_bp=shock, status="inadmissible", reason=str(e)))
            continue
        unhedged = v - base_v
        cds_pnl = h * (c - base_c)
        hedged = v + h * c + cash - base_v
        predicted = sum(b * row["net_usd_per_bp"] for b, row in zip(shock, bucket))
        paired.append(dict(label=label, shock_bp=shock, status="priced",
                           note_pnl=unhedged, cds_pnl=cds_pnl, hedged_pnl=hedged,
                           absolute_move_reduction=abs(unhedged) - abs(hedged),
                           hedge_increased_loss=hedged < min(0, unhedged),
                           linear_bucket_prediction=predicted,
                           linear_residual=hedged-predicted,
                           reconciliation_error=(hedged - unhedged) - cds_pnl))

    # Immediate covered default at 0+: the elapsed accrual within the first period is zero.
    note_cash, protection, accrued = default_settlement(0., fixed_c, h)
    jump_without = note_cash - base_v
    jump_with = note_cash + protection + accrued + cash - base_v
    default = dict(event="covered reference default at 0+", years_accrued=0.,
                   note_recovery_cash=note_cash, protection_cash=protection, cds_accrued_premium=accrued,
                   note_pnl=jump_without, cds_pnl=protection+accrued-h*base_c,
                   hedged_pnl=jump_with, absolute_move_reduction=abs(jump_without)-abs(jump_with),
                   hedge_increased_loss=jump_with < min(0, jump_without))
    default["reconciliation_error"] = (jump_with-jump_without)-default["cds_pnl"]

    hflat = .02
    flat = note_legs(MATURITY, DISCOUNT, StepCurve((MATURITY,), (hflat,)))
    a0, _, b = flat_closed(MATURITY, RATE, hflat)
    flat_ref = NOTIONAL * (fixed_q * a0 + exp(-(RATE+hflat)*MATURITY) + RECOVERY*b)
    flat_err = abs(flat.pv(fixed_q, RECOVERY, NOTIONAL)-flat_ref)
    riskfree = note_legs(MATURITY, DISCOUNT, StepCurve((MATURITY,), (0.,)))
    riskfree_ref = NOTIONAL * (fixed_q * sum(.25 * exp(-RATE*t) for t in DATES)
                               + exp(-RATE*MATURITY))
    riskfree_err = abs(riskfree.pv(fixed_q, RECOVERY, NOTIONAL)-riskfree_ref)
    no_discount = StepCurve((7.,), (0.,))
    segment_table = []
    cumulative = 0.
    for start, end, intensity in zip((0.,)+TENORS, TENORS, base.levels):
        increment = intensity*(end-start)
        cumulative += increment
        segment_table.append(dict(start_year=start, end_year=end, annual_hazard=intensity,
                                  conditional_default=-expm1(-increment),
                                  survival=base.factor(end), cumulative_default=-expm1(-cumulative)))
    loss_ref = NOTIONAL * (1 - RECOVERY) * (1 - base.factor(MATURITY))
    loss_quad = NOTIONAL * (1 - RECOVERY) * quadrature(
        DATES, TENORS, base.levels, (7.,), (0.,))[2]
    loss_pv_zero_rate = NOTIONAL * (1 - RECOVERY) * note_legs(
        MATURITY, no_discount, base).discounted_default_probability

    lookup = {row["label"]:row for row in paired}
    even_residual = {str(b): (lookup[f"parallel_{b:+g}bp"]["hedged_pnl"]
                             + lookup[f"parallel_{-b:+g}bp"]["hedged_pnl"]) / 2
                     for b in (1., .5, .25, .125)}
    ratios = [abs(even_residual[str(b)]/even_residual[str(b/2)]) for b in (1., .5, .25)]
    priced = [row for row in paired if row["status"]=="priced"]
    gates = {
        "issue_at_par": abs(base_v-NOTIONAL) <= 1e-7,
        "flat_and_default_free": max(flat_err, riskfree_err) <= 1e-7,
        "principal_loss_identity": max(abs(loss_ref-loss_quad), abs(loss_ref-loss_pv_zero_rate)) <= 1e-7,
        "conditional_probabilities_recombine": max(abs(
            (base.factor(r["start_year"])-r["survival"])/base.factor(r["start_year"])
              - r["conditional_default"]) for r in segment_table) < 1e-15,
        "fixed_hedge_and_equal_initial_capital": (max(abs(x["protection_notional"]/h-1) for x in sizes)
                                                  < 1e-4 and abs(h*base_c+cash)<1e-7),
        "paired_pnl_reconciles": (max(abs(row["reconciliation_error"]) for row in priced) < 1e-7
                                  and abs(default["reconciliation_error"]) < 1e-7),
        "local_even_residual_quadratic": all(3.9 < ratio < 4.1 for ratio in ratios),
        "parallel_neutral_at_hedge_bump": abs(lookup["parallel_+0.25bp"]["hedged_pnl"]
                                              - lookup["parallel_-0.25bp"]["hedged_pnl"]) < 1e-7,
        "seven_year_quote_has_no_effect": abs(lookup["seven_year_only"]["hedged_pnl"]) < 1e-7,
        "inadmissible_scenario_visible": lookup["inadmissible_short_end"]["status"] == "inadmissible",
        "nonzero_accrual_reduces_cds_cash": default_settlement(.125, fixed_c, h)[2] < 0,
    }
    return dict(scope="Fictional synthetic quarterly CDS and CLN; no actual trade or risk distribution.",
                note_issue_coupon=fixed_q, note_initial_pv=base_v,
                note_notional=NOTIONAL, cds_fixed_coupon=fixed_c, protection_notional=h,
                cds_initial_pv=h*base_c, initial_cash=cash,
                flat_validation_error_usd=float(flat_err), no_default_error_usd=riskfree_err,
                curve=segment_table, expected_undiscounted_5y_principal_loss=loss_ref,
                independent_undiscounted_5y_principal_loss=float(loss_quad),
                hedge_sizing=sizes, bucket_sensitivities=bucket, scenario_pnl=paired,
                immediate_default=default, local_even_residual=even_residual,
                residual_halving_ratios=ratios, gates={k: bool(v) for k,v in gates.items()})


if __name__ == "__main__":
    report = audit()
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if not all(report["gates"].values()):
        raise SystemExit(f"Validation failed: {report['gates']}")
    if len(argv) == 2:
        dest = Path(argv[1])
        dest.write_text(payload, encoding="utf-8")
        rows = [dict(row) for row in report["scenario_pnl"]]
        rows.append(dict(label="immediate_default_0+", status="settled",
                         **{k: report["immediate_default"][k] for k in (
                             "note_pnl", "cds_pnl", "hedged_pnl", "absolute_move_reduction",
                             "hedge_increased_loss", "reconciliation_error")}))
        with dest.with_name("step_6_scenarios.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
            writer.writeheader()
            writer.writerows(rows)
    else:
        print(payload, end="")
