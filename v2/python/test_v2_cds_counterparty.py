import unittest

from cds import StepCurve,quarterly
from v2_cds_counterparty import audit,replacement_value,unilateral_cds


class TestV2CdsCounterparty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=audit()

    def curve(self,x):
        return StepCurve((5.,),(x,))

    def test_audit_gates(self):
        self.assertTrue(all(self.report["gates"].values()), self.report["gates"])

    def test_dirty_closeout_restores_elapsed_accrual_once(self):
        zero=self.curve(0.)
        dates=quarterly(5.)
        self.assertAlmostEqual(replacement_value(.125,dates,zero,zero,.04,.4),-.04*5)
        self.assertAlmostEqual(replacement_value(.25,dates,zero,zero,.04,.4),-.04*4.75)

    def test_all_default_mass_shared_dealer_recovers_fraction_of_claim(self):
        r,h=self.curve(.03),self.curve(.02)
        x=unilateral_cds(5.,r,h,h,0.,.4,.35,common=h,audit_stopped_cashflows=True)
        self.assertEqual(x["unilateral_dealer_only"],0.)
        self.assertAlmostEqual(x["protection_buyer_pv"],.35*x["riskfree_dealer_pv"],places=14)
        self.assertAlmostEqual(x["stopped_cashflow_pv"],x["protection_buyer_pv"],places=14)

    def test_seller_risk_scenario_can_change_buyer_value_sign(self):
        e=self.report["cases"]
        self.assertGreater(e["independent_dealer_and_reference"]["protection_buyer_pv"],0)
        self.assertLess(e["shared_clock_fixed_marginals"]["protection_buyer_pv"],0)

    def test_incompatible_marginals_raise(self):
        with self.assertRaisesRegex(ValueError,"exceeds"):
            unilateral_cds(5.,self.curve(.03),self.curve(.02),self.curve(.019),.01,.4,.35,
                           common=self.curve(.02))


if __name__=="__main__":
    unittest.main()
