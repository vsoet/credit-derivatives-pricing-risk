import unittest

from cln_hedge import audit, default_settlement, note_legs
from cds import StepCurve


class TestNoteAndHedge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit()

    def test_all_validation_gates(self):
        self.assertTrue(all(self.report["gates"].values()), self.report["gates"])

    def test_zero_interest_and_default(self):
        curve = StepCurve((5.,), (0.,))
        legs = note_legs(5., curve, curve)
        self.assertEqual(legs.par_coupon(.4), 0.)
        self.assertEqual(legs.pv(.04, .4), 1.2)

    def test_default_settlement_buyer_sign(self):
        self.assertEqual(default_settlement(.125, .01, 1_000_000.),
                         (400_000., 600_000., -1250.))
        with self.assertRaises(ValueError):
            default_settlement(.26, .01, 1_000_000.)

    def test_held_constant_hedge_regression(self):
        a = self.report
        self.assertAlmostEqual(a["protection_notional"], 1008239.35958, places=2)
        shock = next(r for r in a["scenario_pnl"] if r["label"] == "parallel_+25bp")
        self.assertAlmostEqual(shock["note_pnl"], -11160.918975, places=4)
        self.assertAlmostEqual(shock["hedged_pnl"], .0158316, places=4)
        self.assertAlmostEqual(a["immediate_default"]["hedged_pnl"], 4943.615748, places=4)


if __name__ == "__main__":
    unittest.main()
