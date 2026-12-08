import unittest

from cds import StepCurve
from v2_portfolio import RATE, RATE_NODES, Position, audit, marks


class TestV2Portfolio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit()
        cls.rows = {r["scenario"]: r for r in cls.report["scenarios"]}

    def test_every_gate(self):
        self.assertTrue(all(self.report["gates"].values()), self.report["gates"])

    def test_bought_and_sold_protection_are_opposites(self):
        h = {"Aster": StepCurve(RATE_NODES, (.01, .015, .02, .025))}
        p = [Position("buy", "CDS", 3., 125000., "Aster", .01),
             Position("sell", "CDS", 3., -125000., "Aster", .01)]
        for default in (None, "Aster"):
            prices = marks(p, RATE, h, default)
            self.assertAlmostEqual(prices["buy"], -prices["sell"], places=12)
        self.assertEqual(marks(p, RATE, h, "Aster")["buy"], 75000.)

    def test_birch_default_cash_flows(self):
        r = self.rows["birch_immediate_default"]
        self.assertEqual(r["position_pv"]["birch_cln_3y"], 162500.)
        self.assertEqual(r["position_pv"]["birch_buy_cds_5y"], 393750.)
        self.assertEqual(r["position_pv"]["birch_sell_cds_1y"], -60000.)
        self.assertAlmostEqual(r["full_pnl"], -153750., places=5)

    def test_rate_overlay_is_not_a_credit_jump_hedge(self):
        b = self.rows["rates_up_100bp_refit"]
        self.assertGreater(b["full_pnl"], b["cln_plus_cds_pnl"])
        self.assertAlmostEqual(self.rows["birch_immediate_default"]["rates_overlay_pnl"], 0.)
        self.assertEqual(self.rows["inadmissible_aster_quotes"]["status"], "inadmissible")

    def test_duplicate_or_unknown_inputs_rejected(self):
        h = {"Aster": StepCurve(RATE_NODES, (.01, .015, .02, .025))}
        z = Position("dup", "ZCB", 3., 5.)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            marks([z, z], RATE, h)
        with self.assertRaisesRegex(ValueError, "Unknown"):
            marks([z], RATE, h, "Other")


if __name__ == "__main__":
    unittest.main()
