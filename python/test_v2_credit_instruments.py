import math
import unittest

from cds import StepCurve
from cln_hedge import note_legs
from v2_credit_instruments import audit,corporate_bond,vulnerable_cln


class TestV2CreditInstruments(unittest.TestCase):
    def curve(self,x):
        return StepCurve((5.,),(x,))

    def test_all_evidence_gates(self):
        self.assertTrue(all(audit()["gates"].values()))

    def test_risk_free_semiannual_bond(self):
        r = .027
        c = .04
        legs = corporate_bond(5,self.curve(r),self.curve(0),.35)
        oracle = .5*c*sum(math.exp(-r*k/2) for k in range(1,11))+math.exp(-5*r)
        self.assertAlmostEqual(legs.pv(c),oracle,places=14)

    def test_zero_issuer_simplifies_to_v1_at_every_recovery(self):
        rate,ref = self.curve(.028),self.curve(.025)
        for rec in (0.,.4,.99):
            v2 = vulnerable_cln(5,rate,self.curve(0),ref,.35,rec).pv(.05)
            self.assertAlmostEqual(v2,note_legs(5,rate,ref).pv(.05,rec),places=14)

    def test_fully_shared_hazard_only_tie_settlement(self):
        h = self.curve(.02)
        a = vulnerable_cln(5,self.curve(0),h,h,.3,.4,common=h)
        b = vulnerable_cln(5,self.curve(0),h,h,.3,.4,common=h,
                           tie="reference_write_down_then_issuer_recovery")
        joint = math.exp(-.1)
        self.assertAlmostEqual(a.survival_principal,joint)
        self.assertAlmostEqual(a.pv(0),joint+.3*(1-joint))
        self.assertAlmostEqual(b.pv(0),joint+.12*(1-joint))
        self.assertEqual(a.discounted_default_by_cause["issuer_only"],0.)
        self.assertEqual(a.discounted_default_by_cause["reference_only"],0.)

    def test_hazard_and_contract_validation(self):
        rate,issuer,ref = self.curve(.03),self.curve(.01),self.curve(.02)
        with self.assertRaisesRegex(ValueError,"exceeds"):
            vulnerable_cln(5,rate,issuer,ref,.35,.4,common=self.curve(.011))
        with self.assertRaisesRegex(ValueError,"simultaneous"):
            vulnerable_cln(5,rate,issuer,ref,.35,.4,tie="both")
        with self.assertRaisesRegex(ValueError,"whole number"):
            corporate_bond(4.25,rate,issuer,.4)
        with self.assertRaisesRegex(ValueError,"Recovery"):
            corporate_bond(5,rate,issuer,-.1)


if __name__=="__main__":
    unittest.main()
