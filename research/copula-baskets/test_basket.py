"""Independent small identities and frozen-run acceptance checks."""
import itertools, json, math, unittest
from pathlib import Path
import numpy as np
from numpy.testing import assert_allclose
from scipy.stats import binom
import basket as m

class BasketTests(unittest.TestCase):
    def test_recursion_matches_complete_enumeration(self):
        p=np.array([.023,.13,.44,.72,.91])
        mass=np.zeros(6)
        for states in itertools.product([0,1],repeat=5):
            mass[sum(states)]+=np.prod(np.where(states,p,1-p))
        assert_allclose(m.recursion(p),mass,rtol=0,atol=2e-15)
    def test_independence_recovers_ftd_and_binomial(self):
        p=np.full((2,10),.15)
        w=m.distribution(p,"gaussian",0.,32,1)
        assert_allclose(w[0],binom.pmf(np.arange(11),10,.15),atol=1e-14)
        self.assertAlmostEqual(w[0,0],.85**10,places=14)
        p[0]=np.linspace(.01,.24,10)
        w=m.distribution(p,"gaussian",0.,32,1)
        self.assertAlmostEqual(w[0,0],np.prod(1-p[0]),places=14)
    def test_same_marginals_and_count_mass(self):
        p=np.array([[.01,.025,.031,.04,.051,.060,.071,.085,.093,.1],
                    [.046,.090,.122,.145,.162,.173,.192,.20,.213,.257]])
        for family,r in itertools.product(("gaussian","student_t"),(.2,.7)):
            law=m.distribution(p,family,r,64,12)
            assert_allclose(law.sum(axis=1),1.,atol=2e-12)
            assert_allclose(law@m.COUNT,p.sum(axis=1),atol=2e-7)
            self.assertTrue((law>=0).all())
    def test_flat_single_name_event_time_inversion(self):
        h=np.repeat(np.linspace(.01,.03,10)[:,None],3,axis=1)
        t=np.array([[.01,.05,1.,1.3,2.99,3.,3.01,4.,4.8,4.999]])
        u=-np.expm1(-h[:,0]*t)
        assert_allclose(m.default_times(u,h),t,atol=2e-14)
        self.assertTrue(np.isinf(m.default_times(np.ones((1,10))*.99,h)).all())
    def test_bootstrip_and_tranche_conservation(self):
        for row,c in zip(m.QUOTES_BP,m.curves()):
            fit=[m.cds_legs(m.quarterly(t),m.DISC,c).par_spread(m.R)*1e4 for t in m.TENORS]
            assert_allclose(fit,row,atol=1e-8)
        assert_allclose(np.array([.15,.15,.30])@m.LOSS_ON_COUNT[1:],m.LOSS,atol=1e-15)
    def test_no_losses_full_premium(self):
        times=np.arange(1,241)/48
        d,a=m.legs_from_expected(np.zeros((240,4)),times)
        assert_allclose(d,0.)
        assert_allclose(a,.25*np.exp(-m.RATE*m.COUPONS).sum())
    def test_hedge_cancels_local_cs01_not_dependence(self):
        h=np.array([c.levels for c in m.curves()])
        a=m.semi("gaussian",.2,h,3,40,1)
        b=m.semi("gaussian",.7,h,3,40,1)
        r=m.hedge("gaussian",h,a,b,3,40,1)
        assert_allclose(r["cs01_residual_usd"],0,atol=1e-8)
        assert_allclose(r["cds_rho_shock_usd"],0)
        assert_allclose(r["hedged_rho_shock_usd"],r["unhedged_rho_shock_usd"])
        self.assertLess(r["hedged_rho_shock_usd"][3],-10000.)
    def test_frozen_prices_match_mc_and_quadrature(self):
        p=Path(__file__).resolve().parent/"results/summary.json"
        if not p.is_file():self.skipTest("generate main results first")
        s=json.loads(p.read_text(encoding="utf-8"))
        self.assertLess(s["max_bootstrap_error_bp"],1e-8)
        for name,x in s["scenarios"].items():
            with self.subTest(scenario=name):
                sd=np.asarray(x["monte_carlo"]["se_bp"])
                residual=np.abs(np.asarray(x["spread_bp"])-x["monte_carlo"]["spread_bp"])
                # Four standard errors plus 0.04 bp for exact-vs-grid settlement.
                self.assertTrue(np.all(residual<4*sd+.04),str((residual,sd)))
                self.assertLess(max(abs(np.array(x["coarse_minus_refined_bp"]))),.12)
                self.assertLess(x["max_count_mean_error"],3e-7)
                self.assertLess(x["max_pmf_mass_error"],2e-12)
if __name__=="__main__":unittest.main()

