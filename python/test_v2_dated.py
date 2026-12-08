import copy
import json
import unittest
from pathlib import Path

from v2_dated import CONVENTION, price

DATA=Path(__file__).resolve().parents[1]/"data"


def fixture(which):
    raw=json.loads((DATA/f"isda_usd_{which}.json").read_text())
    request=dict(convention=CONVENTION,trade_date=raw["cases"][0]["trade"],
                 calendar=dict(source="Historical test fixture, not a general holiday calendar",
                               coverage_from="2022-01-01",coverage_through="2053-12-31",
                               holidays=["2022-06-20","2033-06-20","2039-06-20",
                                         "2044-06-20","2050-06-20"]),
                 ois_quotes=[dict(months=m,annual_decimal=q) for m,q in raw["sofr_quotes_months_decimal"]],
                 contracts=[dict(id=str(r["row"]),maturity=r["maturity"],quote_type="CONVENTIONAL_SPREAD_BP",
                                 spread_bp=r["spread"],coupon_bp=r["coupon"],
                                 recovery=r["recovery"],notional_usd=raw["notional_usd"]) for r in raw["cases"]])
    return raw,request


class TestDatedAdapter(unittest.TestCase):
    @unittest.skipUnless(all((DATA/f"isda_usd_{d}.json").is_file() for d in (20220621,20220622)),
                         "Optional official reference fixtures not supplied")
    def test_both_historical_dates(self):
        for which in (20220621,20220622):
            with self.subTest(which=which):
                raw,req=fixture(which)
                found=price(req)
                for expected,actual in zip(raw["cases"],found["contracts"]):
                    self.assertEqual(actual["step_in"],expected["start"])
                    self.assertEqual(actual["settlement"],expected["settle"])
                    self.assertEqual(actual["accrued_days"],expected["days"])
                    self.assertLess(abs(actual["upfront"]-expected["upfront"]),1e-8)
                    self.assertLess(abs(actual["cash"]-expected["cash"])/raw["notional_usd"],1e-8)

    def test_synthetic_schedule_and_settlement(self):
        req=json.loads((DATA/"v2_dated_example.json").read_text(encoding="utf-8"))
        par, off_market = price(req)["contracts"]
        self.assertEqual(par["step_in"], "2027-06-23")
        self.assertEqual(par["settlement"], "2027-06-25")
        self.assertEqual(par["accrued_days"], 1)
        self.assertAlmostEqual(par["upfront"], 0., places=13)
        self.assertGreater(off_market["upfront"], 0.)
        for result in (par, off_market):
            self.assertAlmostEqual(result["cash"]+result["accrued"],
                                   1_000_000*result["upfront"], places=7)

    def test_reject_mixed_quote_units_and_missing_coverage(self):
        req=json.loads((DATA/"v2_dated_example.json").read_text(encoding="utf-8"))
        a=copy.deepcopy(req)
        a["contracts"][0]["quote_type"]="PAR_SPREAD_BP"
        with self.assertRaisesRegex(ValueError,"conventional spread"):
            price(a)
        a=copy.deepcopy(req)
        a["contracts"][0]["maturity"]="2030-09-20"
        with self.assertRaisesRegex(ValueError,"last OIS knot"):
            price(a)
        a=copy.deepcopy(req)
        a["calendar"]["coverage_from"]="2027-06-23"
        with self.assertRaisesRegex(ValueError,"coverage"):
            price(a)


if __name__=="__main__":
    unittest.main()
