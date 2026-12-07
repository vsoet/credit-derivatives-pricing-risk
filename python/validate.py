"""Run the independent synthetic validation and print the audit as JSON."""
from __future__ import annotations

import json
from decimal import Decimal, localcontext
from math import exp
from pathlib import Path
from sys import argv

import numpy as np

from cds import StepCurve, bootstrap, cds_legs, quarterly

TENORS = (1., 3., 5., 7.)
TRUE_HAZARDS = (0.01, 0.015, 0.02, 0.025)
RATE = 0.03
RECOVERY = 0.4
TOL_PV = 1e-10
TOL_HAZARD = 1e-8
DISCOUNT = StepCurve((7.,), (RATE,))
NODES, WEIGHTS = np.polynomial.legendre.leggauss(16)


def flat_closed(maturity, rate, hazard):
    """Independent analytic formulas with high precision and a k=0 branch."""
    with localcontext() as ctx:
        ctx.prec = 65
        d = lambda x: Decimal(str(x))
        h, k, delta, T = d(hazard), d(rate) + d(hazard), d(0.25), d(maturity)
        if k:
            end = (-k * T).exp()
            one = (-k * delta).exp()
            discounted_default = h * (1 - end) / k
            scheduled = delta * one * (1 - end) / (1 - one)
            accrued = h * (1 - (1 + k * delta) * one) / k**2 * (1 - end) / (1 - one)
        else:
            scheduled = T
            discounted_default = h * T
            accrued = h * T * delta / 2
        return np.array([float(scheduled), float(accrued), float(discounted_default)])


def quadrature(dates, hazard_nodes, hazards, discount_nodes=(7.,), rates=(RATE,)):
    """Independent Gauss-Legendre cash-flow reference on each smooth subinterval."""
    def integrated(t, ends, levels):
        starts = (0.,) + tuple(ends[:-1])
        return sum(h * max(0., min(t, right) - left)
                   for left, right, h in zip(starts, ends, levels))

    def ds(t):
        return exp(-integrated(t, hazard_nodes, hazards)
                   -integrated(t, discount_nodes, rates))

    a0 = ad = b = 0.
    for previous, current in zip((0.,) + tuple(dates), dates):
        a0 += (current - previous) * ds(current)
        cuts = sorted({previous, current, *(x for x in (*hazard_nodes, *discount_nodes)
                                              if previous < x < current)})
        for l, u in zip(cuts, cuts[1:]):
            half, mid = (u - l) / 2, (u + l) / 2
            for xi, wi in zip(NODES, WEIGHTS):
                t = mid + half * xi
                h = next(value for node, value in zip(hazard_nodes, hazards) if t <= node)
                density = half * wi * h * ds(t)
                b += density
                ad += (t - previous) * density
    return np.array([a0, ad, b])


def components(legs):
    return np.array([legs.scheduled_annuity, legs.default_annuity, legs.discounted_default])


def _par_reference(values):
    return (1 - RECOVERY) * values[2] / (values[0] + values[1])


def _spreads(hazards):
    hc = StepCurve(TENORS, tuple(hazards))
    return np.array([cds_legs(quarterly(t), DISCOUNT, hc).par_spread(RECOVERY) for t in TENORS])


def _jacobian(h, step):
    eye = np.eye(len(h))
    return np.column_stack([(_spreads(h + step * e) - _spreads(h - step * e)) / (2 * step)
                            for e in eye])


def audit():
    comparisons = [(1., .03, .01), (5., .03, .02), (7., .03, .025),
                   (5., .03, 0.), (5., 0., 0.), (5., -.012, .012),
                   (5., -.012 + 1e-10, .012), (5., -.012 - 1e-10, .012)]
    flat_errors = []
    for t, r, h in comparisons:
        observed = cds_legs(quarterly(t), StepCurve((t,), (r,)), StepCurve((t,), (h,)))
        flat_errors.append(np.abs(components(observed) - flat_closed(t, r, h)))

    refs = [quadrature(quarterly(t), TENORS, TRUE_HAZARDS) for t in TENORS]
    quotes = np.array([_par_reference(v) for v in refs])
    fit = bootstrap(TENORS, quotes, DISCOUNT, RECOVERY)
    pv = [cds_legs(quarterly(t), DISCOUNT, fit).buyer_pv(s, RECOVERY)
          for t, s in zip(TENORS, quotes)]
    fit_h = np.array(fit.levels)
    errors = [np.abs(components(cds_legs(quarterly(t), DISCOUNT, fit)) - ref)
              for t, ref in zip(TENORS, refs)]
    t = 2.
    ref = quadrature(quarterly(t), TENORS, TRUE_HAZARDS)
    computed = cds_legs(quarterly(t), DISCOUNT, fit)
    omitted_par = _par_reference(ref)
    # Also check the off-market buyer PV with a frozen 100 bp running coupon.
    omitted_c = 0.01
    omitted_pv = (1 - RECOVERY) * ref[2] - omitted_c * (ref[0] + ref[1])

    jac = _jacobian(fit_h, 1e-6)
    refined = _jacobian(fit_h, 5e-7)
    u, s, _ = np.linalg.svd(jac)
    bumps = []
    for direction_name, direction in [("parallel_unit_l2", np.ones(4) / 2),
                                      ("weakest_quote_direction", u[:, -1]),
                                      *((f"{int(t)}y_quote", e) for t, e in zip(TENORS, np.eye(4)))]:
        for h in (1e-4, 5e-5, 1e-5):
            ds = h * direction
            predicted = np.linalg.solve(jac, ds)
            actual = np.asarray(bootstrap(TENORS, quotes + ds, DISCOUNT, RECOVERY).levels) - fit_h
            abs_error = float(np.linalg.norm(actual - predicted))
            bumps.append({"direction": direction_name, "l2_quote_bump_bp": h * 1e4,
                          "quote_change_bp": (ds * 1e4).tolist(),
                          "predicted_hazard_change_bp": (predicted * 1e4).tolist(),
                          "actual_hazard_change_bp": (actual * 1e4).tolist(),
                          "l2_hazard_amplification": float(np.linalg.norm(actual) / h),
                          "l2_error_hazard_bp": abs_error * 1e4,
                          "relative_error": abs_error / float(np.linalg.norm(actual))})

    survival = [fit.factor(t) for t in TENORS]
    samples = [fit.factor(float(t)) for t in np.linspace(0., TENORS[-1], 701)]
    continuity = max(abs(fit.factor(t) - exp(-sum(fit_h[j] * (TENORS[j] - ((0.,) + TENORS)[j])
                                                 for j in range(i + 1))))
                     for i, t in enumerate(TENORS))

    report = {
        "scope": "Synthetic quarterly CDS only; no ISDA benchmark or note/hedge valuation.",
        "units": {"year_fractions": "years", "rates": "annual decimal unless labelled bp",
                  "pv": "USD per USD notional", "jacobian": "decimal quote rate / decimal hazard rate"},
        "baseline_rate": RATE, "recovery": RECOVERY, "tenors_years": TENORS,
        "case_count_flat_analytic": len(comparisons),
        "max_flat_component_errors_A0_Ad_B": np.max(flat_errors, axis=0).tolist(),
        "curve": [{"tenor_years": t, "quote_bp": float(q * 1e4), "true_hazard": h,
                   "fitted_hazard": fitted, "survival": p, "cumulative_default_probability": 1-p,
                   "reprice_pv": float(e)}
                  for t, q, h, fitted, p, e in zip(TENORS, quotes, TRUE_HAZARDS, fit.levels, survival, pv)],
        "max_reprice_pv": max(map(abs, pv)),
        "max_hazard_error_per_year": float(np.max(np.abs(fit_h - TRUE_HAZARDS))),
        "max_quad_leg_error_A0_Ad_B": np.max(errors, axis=0).tolist(),
        "survival_at_nodes_max_error": continuity,
        "survival_nonincreasing": all(x >= y > 0 for x, y in zip(samples, samples[1:])),
        "omitted_2y_cds": {"reference_par_bp": omitted_par * 1e4,
                           "fitted_par_bp": computed.par_spread(RECOVERY) * 1e4,
                           "coupon": omitted_c, "reference_buyer_pv": float(omitted_pv),
                           "fitted_buyer_pv": computed.buyer_pv(omitted_c, RECOVERY),
                           "max_leg_error": float(np.max(np.abs(components(computed) - ref)))},
        "condition_diagnostic": {"jacobian": jac.tolist(), "central_diff_step": 1e-6,
                                 "jacobian_max_refinement_change": float(np.max(np.abs(jac - refined))),
                                 "singular_values": s.tolist(), "sigma_min": float(s[-1]),
                                 "inverse_operator_norm": 1 / float(s[-1]),
                                 "condition_number_2": float(s[0] / s[-1]), "bumps": bumps},
    }
    gates = {
        "flat_analytic": max(report["max_flat_component_errors_A0_Ad_B"]) <= TOL_PV,
        "all_nodes_reprice": report["max_reprice_pv"] <= TOL_PV,
        "recover_generating_hazards": report["max_hazard_error_per_year"] <= TOL_HAZARD,
        "independent_leg_quadrature": max(report["max_quad_leg_error_A0_Ad_B"]) <= TOL_PV,
        "survival": continuity <= 1e-14 and report["survival_nonincreasing"],
        "omitted_2y": abs(computed.buyer_pv(omitted_c, RECOVERY) - omitted_pv) <= TOL_PV
                      and abs(computed.par_spread(RECOVERY) - omitted_par) <= TOL_PV
                      and report["omitted_2y_cds"]["max_leg_error"] <= TOL_PV,
        "jacobian_stable_full_rank": s[-1] > 0 and np.max(np.abs(jac - refined)) <= 1e-8,
        "bump_response": max(x["relative_error"] for x in bumps) < 0.01
                         and all(a["l2_error_hazard_bp"] > b["l2_error_hazard_bp"]
                                 for a, b in zip(bumps, bumps[1:]) if a["direction"] == b["direction"]),
    }
    report["gates"] = {k: bool(v) for k, v in gates.items()}
    return report


if __name__ == "__main__":
    result = audit()
    if not all(result["gates"].values()):
        raise SystemExit(f"Validation failed: {result['gates']}")
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if len(argv) == 2:
        Path(argv[1]).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
