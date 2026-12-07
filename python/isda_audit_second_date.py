"""Out-of-date-sample check of the unchanged USD converter against a second grid."""
from datetime import date
import json
from math import fsum
from pathlib import Path
import sys

from isda_usd import NYM, add_months, advance, cds_periods, convert, mod_following, ois_bootstrap

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "isda_usd_20220622.json"


def audit():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases, quotes, notional = data["cases"], data["sofr_quotes_months_decimal"], data["notional_usd"]
    trade = date.fromisoformat(cases[0]["trade"])
    discount = ois_bootstrap(trade, quotes)
    spot = advance(trade, 2, NYM)
    spot_df = discount.df(spot)
    curve_rows = []
    for months, quoted in quotes:
        unadjusted = add_months(spot, months)
        payments = [mod_following(add_months(unadjusted, -n), NYM)
                    for n in reversed(range(0, months, 12))]
        accruals = [(b-a).days/360 for a,b in zip([spot]+payments[:-1], payments)]
        spot_dfs = [discount.df(t)/spot_df for t in payments]
        implied = (1-spot_dfs[-1])/fsum(a*d for a,d in zip(accruals, spot_dfs))
        curve_rows.append({"months":months, "quote_decimal":quoted, "implied_decimal":implied,
                           "signed_error":implied-quoted})
    checks = {"step_in":"start", "settlement":"settle", "accrued_days":"days"}
    factors = {"upfront":1, "cash":notional, "price":100, "accrued":notional}
    rows = []
    for expected in cases:
        if date.fromisoformat(expected["trade"]) != trade:
            raise ValueError("Mixed benchmark trade dates")
        maturity = date.fromisoformat(expected["maturity"])
        args = (trade, maturity, discount, expected["spread"]/1e4,
                expected["coupon"]/1e4, expected["recovery"], notional)
        actual = convert(*args)
        weekday_actual = convert(*args, holidays=frozenset())
        schedule = cds_periods(trade, maturity)[-1]
        weekday_only_schedule = cds_periods(trade, maturity, frozenset())[-1]
        rows.append({
            "row":expected["row"], "inputs":{k:expected[k] for k in
                ("trade","maturity","coupon","spread","recovery")},
            "expected":{k:expected[k] for k in (*checks.values(), *factors)},
            "actual":actual,
            "exact_dates_and_day_counts":{k:actual[k] == expected[v] for k,v in checks.items()},
            "signed_error_per_unit_notional":{k:(actual[k]-expected[k])/v for k,v in factors.items()},
            "first_accrual_boundary":schedule[0][0].isoformat(),
            "weekday_only_boundary":weekday_only_schedule[0][0].isoformat(),
            "weekday_only_accrued_days":weekday_actual["accrued_days"],
        })
    maxima = {k:max(abs(x["signed_error_per_unit_notional"][k]) for x in rows) for k in factors}
    max_ois = max(abs(x["signed_error"]) for x in curve_rows)
    tolerance = 1e-8
    gates = {
        "all_dates_and_counts_exact":all(all(row["exact_dates_and_day_counts"].values()) for row in rows),
        "all_pricing_discrepancies_within_tolerance":max(maxima.values()) <= tolerance,
        "all_ois_quotes_reprice":max_ois <= 1e-12,
        "different_accrual_and_settlement_from_first_date":all(
            r["actual"]["step_in"] == "2022-06-23" and r["actual"]["settlement"] == "2022-06-27"
            and r["actual"]["accrued_days"] == 2 and r["first_accrual_boundary"] == "2022-06-21"
            for r in rows),
        "weekdays_only_changes_accrual":all(
            r["weekday_only_boundary"] == "2022-06-20" and r["weekday_only_accrued_days"] == 3
            for r in rows),
    }
    return {"source":data["source"], "trade_date":trade.isoformat(), "sofr_spot_date":spot.isoformat(),
            "notional_usd":notional, "scope":"Second historical SOFR grid, same unchanged USD converter.",
            "case_count":len(rows), "tolerance_per_unit_notional":tolerance, "gates":gates,
            "max_abs_amount_discrepancies_per_unit_notional":maxima,
            "max_abs_ois_repricing_error_decimal":max_ois,
            "ois_repricing":curve_rows, "cases":rows}


if __name__ == "__main__":
    a = audit()
    payload = json.dumps(a, indent=2, allow_nan=False) + "\n"
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    if not all(a["gates"].values()):
        raise SystemExit("Second-date USD reference check failed")
