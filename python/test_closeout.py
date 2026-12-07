import unittest

from closeout_stress import run


class TestCloseout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run()
        cls.rows = {row["scenario"]: row for row in cls.report["market_and_model_stresses"]}

    def test_all_gates(self):
        self.assertTrue(all(self.report["gates"].values()), self.report["gates"])

    def test_rate_and_combined_examples(self):
        self.assertAlmostEqual(self.rows["rate_up_refit"]["hedged_pnl"], -43992.75, places=2)
        self.assertGreater(self.rows["combined_spread_and_rate"]["hedged_pnl"], -43992.75)
        self.assertAlmostEqual(self.report["combined_minus_sum_of_standalone"]["hedged_pnl"],
                               433.06202, places=4)

    def test_recovery_mechanisms_are_distinct(self):
        self.assertLess(self.rows["settlement_recovery_up"]["hedged_pnl"], -58.)
        self.assertLess(abs(self.rows["model_recovery_up_refit"]["hedged_pnl"]), .02)

    def test_midperiod_default_is_not_initial_default(self):
        at_zero, during = self.report["defaults"]
        self.assertGreater(at_zero["hedged_pnl"], 4900)
        self.assertAlmostEqual(during["cds_accrued"], -1196.945119, places=5)
        self.assertAlmostEqual(during["hedged_pnl"], -7.27436, places=4)


if __name__ == "__main__":
    unittest.main()
