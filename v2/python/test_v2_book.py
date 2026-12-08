import copy
import json
import unittest
from pathlib import Path

from v2_book import value


class TestPortableBook(unittest.TestCase):
    def setUp(self):
        self.book=json.loads((Path(__file__).resolve().parents[1]/"data"/"v2_book_example.json").read_text())

    def test_generic_example_and_zero_shock(self):
        a=value(self.book)
        self.assertEqual(len(a["position_pv"]),7)
        self.assertEqual(a["scenarios"]["unshocked"]["book_pnl"],0.)
        self.assertLess(a["scenarios"]["issuer_stress"]["position_pnl"]["note_vulnerable"],0.)
        self.assertEqual(a["scenarios"]["issuer_stress"]["position_pnl"]["ref_cds"],0.)
        self.assertAlmostEqual(a["scenarios"]["issuer_stress"]["position_pnl"]["dealer_cds"],17.6211,places=3)

    def test_reject_ineligible_fx_missing_and_impossible_common_shock(self):
        a=copy.deepcopy(self.book)
        a["currency"]="EUR"
        with self.assertRaisesRegex(ValueError,"Only USD"):
            value(a)
        a=copy.deepcopy(self.book)
        a["positions"][0]["reference"]="unknown"
        with self.assertRaisesRegex(ValueError,"Unknown issuer"):
            value(a)
        a=copy.deepcopy(self.book)
        a["positions"][2]["common_shock"]["levels_annual"]=[.50]*3
        with self.assertRaises(ValueError):
            value(a)


if __name__=="__main__":
    unittest.main()
