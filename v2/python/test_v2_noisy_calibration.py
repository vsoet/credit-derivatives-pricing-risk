"""Unit and small paired-fixture regressions for synthetic noisy quote calibration."""
import unittest

import numpy as np

from cds import CalibrationError
from v2_noisy_calibration import (
    HELD_OUT, NODES, OBSERVED, QuarterlyCurve, Quote, _truth,
    fit_quotes, interpolate_bootstrap, recovery_sensitivity, simulate,
)


class NoisyCalibrationTest(unittest.TestCase):
    def setUp(self):
        self.rate, self.recovery = .03, .4
        self.h = (.017,.022,.014,.023,.029)
        self.clean = _truth(NODES,self.h,self.rate,self.recovery,OBSERVED)
        self.quotes = [Quote(t,s-2,s+2) for t,s in zip(OBSERVED,self.clean)]

    def test_vectorized_pricer_matches_original(self):
        for rate in (.07,.03,-.017,-.03):
            cases = OBSERVED + HELD_OUT
            q = QuarterlyCurve(NODES,cases,rate,self.recovery)
            np.testing.assert_allclose(q.par_bp(self.h),
                _truth(NODES,self.h,rate,self.recovery,cases),atol=1e-10,rtol=0)

    def test_clean_midpoints_recover_known_hazards(self):
        actual = interpolate_bootstrap(self.quotes,self.rate,self.recovery)
        np.testing.assert_allclose(actual,self.h,atol=1e-10,rtol=0)

    def test_missing_node_fit_and_rank_deficiency_reported(self):
        quotes = [Quote(t,None,None) if t == 3 else q for t,q in zip(OBSERVED,self.quotes)]
        with self.assertRaisesRegex(CalibrationError,"missing calibration-node"):
            interpolate_bootstrap(quotes,self.rate,self.recovery)
        fit = fit_quotes(quotes,self.rate,self.recovery)
        self.assertTrue(fit.converged)
        self.assertEqual(fit.observations,9)
        self.assertEqual(fit.weighted_jacobian_rank,5)
        sparse = fit_quotes(self.quotes[:1],self.rate,self.recovery)
        self.assertEqual(sparse.weighted_jacobian_rank,1)
        self.assertEqual(sparse.weighted_jacobian_sigma_min,0.)
        self.assertTrue(all(x>0 for x in sparse.hazards))

    def test_invalid_rows_rejected(self):
        for bad in (Quote(1,10,5),Quote(1,None,5),Quote(1,-1,1),
                    Quote(1,float("inf"),float("inf"))):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,"Invalid|crossed"):
                fit_quotes([bad],self.rate,self.recovery)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            fit_quotes(self.quotes+[self.quotes[0]],self.rate,self.recovery)

    def test_inadmissible_exact_midpoints_and_robust_residual(self):
        quotes = self.quotes.copy()
        quotes[4] = Quote(5,.4,.6)  # very narrow inconsistent quote at a calibration node
        with self.assertRaises(CalibrationError):
            interpolate_bootstrap(quotes,self.rate,self.recovery)
        fit = fit_quotes(quotes,self.rate,self.recovery)
        self.assertTrue(fit.converged)
        self.assertIn(5.,fit.flagged_tenors)
        self.assertTrue(all(x>0 for x in fit.hazards))

    def test_conditional_recovery_moves_hazard_without_destroying_fit(self):
        r = recovery_sensitivity()["same_quote_rows"]
        self.assertTrue(all(x["converged"] for x in r))
        self.assertLess(max(x["observed_fit_rmse_bp"] for x in r),.3)
        self.assertLess(r[0]["hazards"][-1],r[1]["hazards"][-1])
        self.assertLess(r[1]["hazards"][-1],r[2]["hazards"][-1])

    def test_seeded_pairing_and_fixture_replay(self):
        report = simulate(seed=9157,trials=2)
        self.assertEqual(report,simulate(seed=9157,trials=2))
        self.assertEqual(len(report["fixtures"]),8)
        self.assertEqual(len(report["trials"]),24)
        for r in report["summaries"]:
            self.assertEqual(r["n_success"]+r["n_failed"],2)


if __name__=="__main__":
    unittest.main()
