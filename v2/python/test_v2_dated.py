"""Dated convention checks on fictional quotes and an invented closure."""
import copy
import json
import unittest
from pathlib import Path

from v2_dated import price

def fixture():
    p=Path(__file__).resolve().parents[1]/"data"/"v2_dated_example.json"
    return json.loads(p.read_text(encoding="utf-8"))

class TestDatedAdapter(unittest.TestCase):
    def test_fictional_holiday_par_and_cash_reconciliation(self):
        req=fixture()
        out=price(req)
        first, par=out["contracts"]
        self.assertEqual(first["settlement"],"2027-03-25")
        plain=copy.deepcopy(req)
        plain["calendar"]["holidays"]=[]
        self.assertEqual(price(plain)["contracts"][0]["settlement"],"2027-03-24")
        self.assertGreater(first["upfront"],0)
        self.assertAlmostEqual(par["upfront"],0.,places=10)
        self.assertAlmostEqual(first["cash"]+first["accrued"],1e6*first["upfront"],places=8)

    def test_reject_mixed_units_and_incomplete_coverage(self):
        for key,value,error in [
            ("quote_type","PAR_SPREAD_BP","conventional spread"),
            ("maturity","2038-03-20","last OIS knot"),
        ]:
            req=fixture()
            req["contracts"][0][key]=value
            with self.assertRaisesRegex(ValueError,error):
                price(req)
        req=fixture()
        req["calendar"]["coverage_from"]="2027-03-19"
        with self.assertRaisesRegex(ValueError,"coverage"):
            price(req)
