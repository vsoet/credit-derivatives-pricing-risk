"""Audit original USD converter against the frozen external fixtures."""
from datetime import date
from math import fsum
import json
from pathlib import Path
import sys

from isda_usd import NYM, add_months, advance, cds_periods, convert, mod_following, ois_bootstrap

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "isda_usd_20220621.json"


def audit():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases = fixture["cases"]
    notional = fixture["notional_usd"]
    trade = date.fromisoformat(cases[0]["trade"])
    quotes = fixture["sofr_quotes_months_decimal"]
    discount = ois_bootstrap(trade, quotes)
    spot = advance(trade, 2, NYM)
    spot_df = discount.df(spot)
    curve_audit = []
    for months, quote in quotes:
        nominal = add_months(spot, months)
        end = mod_following(nominal, NYM)
        dates = [mod_following(add_months(nominal, -n), NYM)
                 for n in reversed(range(0, months, 12))]
        swap_annuity = fsum((b-a).days/360 * discount.df(b)/spot_df
                            for a,b in zip([spot]+dates[:-1], dates))
        par = (1-discount.df(end)/spot_df)/swap_annuity
        curve_audit.append({"months": months, "maturity": end.isoformat(), "input": quote,
                            "par_reprice": par, "error": par-quote,
                            "discount_factor_trade_basis": discount.df(end)})
    # Fixed grid's synthetic XLSX cases have ACT/360 risk-free accrual in USD.
    date_keys = {"step_in":"start", "settlement":"settle", "accrued_days":"days"}
    number_keys = {"cash":notional, "accrued":notional, "upfront":1, "price":100}
    comparisons = []
    for ref in cases:
        assert ref["trade"] == trade.isoformat(), "mixed trade dates require separate curves"
        maturity = date.fromisoformat(ref["maturity"])
        args = (trade,maturity,discount,ref["spread"]/1e4,
                ref["coupon"]/1e4,ref["recovery"],notional)
        model = convert(*args)
        _, _, correct_periods = cds_periods(trade,maturity,NYM)
        no_nym = convert(*args,holidays=frozenset())
        _, _, weekday_periods = cds_periods(trade,maturity,frozenset())
        which = {key: model[key] == ref[other] for key,other in date_keys.items()}
        error = {key: (model[key]-ref[key])/factor for key,factor in number_keys.items()}
        comparisons.append({"row": ref["row"], "maturity": ref["maturity"],
                            "coupon_bp": ref["coupon"], "conventional_spread_bp": ref["spread"],
                            "recovery": ref["recovery"], "date_count_matches": which,
                            "signed_error_per_unit_notional": error,
                            "computed": model,
                            "expected":{key: ref[key] for key in (*date_keys.values(),*number_keys)},
                            "first_accrual_boundary": correct_periods[0][0].isoformat(),
                            "weekday_only_first_accrual_boundary": weekday_periods[0][0].isoformat(),
                            "weekday_only_days_accrued": no_nym["accrued_days"],
                            "weekday_only_accrued_usd": no_nym["accrued"]})
    maxima = {key:max(abs(c["signed_error_per_unit_notional"][key]) for c in comparisons)
              for key in number_keys}
    tol = 1e-8
    gates = {
        "ois_par_repricing": max(abs(c["error"]) for c in curve_audit) <= 1e-12,
        "all_dates_and_day_counts_exact": all(all(c["date_count_matches"].values()) for c in comparisons),
        "all_amounts_within_tolerance": max(maxima.values()) <= tol,
        "holiday_changes_accrual_boundary": all(c["first_accrual_boundary"] == "2022-06-21"
                                               and c["weekday_only_first_accrual_boundary"] == "2022-06-20"
                                               and c["weekday_only_days_accrued"] == 2
                                               and c["computed"]["accrued_days"] == 1 for c in comparisons),
    }
    return {"benchmark":fixture["source"], "notional_usd":notional,
            "scope":"Selected June 21, 2022 USD SOFR cases; not a general ISDA compliance claim.",
            "case_count":len(comparisons), "absolute_amount_tolerance_per_unit_notional":tol,
            "trade_date":trade.isoformat(), "spot_date":spot.isoformat(),
            "ois_reprices":curve_audit, "max_abs_errors_per_unit_notional":maxima,
            "cases":comparisons, "gates":gates}


if __name__ == "__main__":
    report = audit()
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    if not all(report["gates"].values()):
        raise SystemExit("Official reconciliation failed")
