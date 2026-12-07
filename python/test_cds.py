import unittest
from math import exp

import numpy as np

from cds import CalibrationError, StepCurve, bootstrap, cds_legs, quarterly
from validate import audit, components, quadrature


class TestCDS(unittest.TestCase):
    def test_independent_validation_gates(self):
        result = audit()
        self.assertTrue(all(result["gates"].values()), result["gates"])

    def test_crosses_non_coupon_curve_knots(self):
        dates = quarterly(2.)
        r = StepCurve((.13, .81, 2.), (.03, -.01, .04))
        h = StepCurve((.12, 1.17, 2.), (.01, .03, .015))
        ref = quadrature(dates, h.nodes, h.levels, r.nodes, r.levels)
        np.testing.assert_allclose(components(cds_legs(dates, r, h)), ref,
                                   atol=2e-14, rtol=0)

    def test_no_default(self):
        rate = StepCurve((3.,), (.03,))
        h = StepCurve((3.,), (0.,))
        x = cds_legs(quarterly(3.), rate, h)
        self.assertEqual(x.discounted_default, 0.)
        self.assertEqual(x.default_annuity, 0.)
        self.assertEqual(x.par_spread(.4), 0.)
        self.assertAlmostEqual(x.buyer_pv(.01, .4), -.01 * sum(
            .25 * exp(-.03 * t) for t in quarterly(3.)), places=14)

    def test_buyer_sign_and_notional_scaling(self):
        r = StepCurve((5.,), (.03,))
        h = StepCurve((5.,), (.02,))
        x = cds_legs(quarterly(5.), r, h)
        par = x.par_spread(.4)
        self.assertAlmostEqual(x.buyer_pv(par, .4), 0., places=14)
        self.assertGreater(x.buyer_pv(par - .001, .4), 0)
        self.assertLess(x.buyer_pv(par + .001, .4), 0)
        self.assertAlmostEqual(x.buyer_pv(.01, .4, 1e6), 1e6 * x.buyer_pv(.01, .4))

    def test_continuous_premium_is_separate_benchmark(self):
        t, h, r, recovery = 5., .02, .03, .4
        analytic_b = h * (1 - exp(-(r+h)*t)) / (r+h)
        analytic_continuous_annuity = (1 - exp(-(r+h)*t)) / (r+h)
        x = cds_legs(quarterly(t), StepCurve((t,), (r,)), StepCurve((t,), (h,)))
        self.assertAlmostEqual(x.discounted_default, analytic_b, places=14)
        self.assertAlmostEqual((1-recovery)*x.discounted_default / analytic_continuous_annuity,
                               (1-recovery)*h, places=14)
        self.assertGreater(abs(x.par_spread(recovery) - (1-recovery)*h), 1e-6)

    def test_future_intensity_does_not_change_earlier_legs(self):
        r = StepCurve((7.,), (.03,))
        a = StepCurve((1., 3., 7.), (.01, .02, .04))
        b = StepCurve((1., 3., 7.), (.01, .02, .80))
        self.assertEqual(cds_legs(quarterly(3.), r, a), cds_legs(quarterly(3.), r, b))

    def test_zero_segment_can_calibrate(self):
        r = StepCurve((3.,), (.03,))
        h = bootstrap((1., 3.), (0., 0.), r, .4)
        self.assertEqual(h.levels, (0., 0.))

    def test_reject_inadmissible_quotes(self):
        r = StepCurve((3.,), (.03,))
        with self.assertRaisesRegex(CalibrationError, "3y.*attainable minimum"):
            bootstrap((1., 3.), (.02, 0.), r, .4)
        with self.assertRaisesRegex(CalibrationError, "1y.*hazard cap"):
            bootstrap((1.,), (.02,), r, .4, hazard_cap=.001)

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            StepCurve((1., 1.), (.03, .03))
        with self.assertRaises(ValueError):
            quarterly(1.1)
        r = StepCurve((3.,), (.03,))
        with self.assertRaises(ValueError):
            cds_legs(quarterly(3.), r, StepCurve((3.,), (-.01,)))
        with self.assertRaises(ValueError):
            cds_legs(quarterly(4.), r, StepCurve((4.,), (.01,)))


if __name__ == "__main__":
    unittest.main()
