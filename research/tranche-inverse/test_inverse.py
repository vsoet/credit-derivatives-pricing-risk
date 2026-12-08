import unittest
import numpy as np
from scipy.stats import binom
import inverse as m

class Audit(unittest.TestCase):
    def test_binomial_handles_endpoints(self):
        k=np.arange(6)
        np.testing.assert_allclose(m.binomial(k,5,.034),binom.pmf(k,5,.034),atol=2e-15)
        np.testing.assert_equal(m.binomial(k,5,0),[1,0,0,0,0,0])
        np.testing.assert_equal(m.binomial(k,5,1),[0,0,0,0,0,1])

    def test_clayton_independent_first_and_second_marginals(self):
        th=.78
        p=m.clayton(th,96)
        np.testing.assert_allclose(p.sum(),1.,atol=2e-12)
        self.assertLess(abs(m.E[1]@p-m.PD),2e-8)
        moment=(m.K*(m.K-1)/(m.N*(m.N-1)))@p
        copula=(2*m.PD**(-th)-1)**(-1/th)
        self.assertLess(abs(moment-copula),2e-8)

    def test_clock_reproduces_single_name_marginal(self):
        prior=m.clayton(0.)
        results=np.einsum("j,tjk->tk",prior,m.kernels())
        oracle=binom.pmf(m.K,m.N,m.P[:,None])
        np.testing.assert_allclose(results,oracle,atol=5e-14,rtol=3e-12)

    def test_pricer_by_cashflow_ledger(self):
        j=37
        p=.03
        k=np.arange(j+1)
        def loss(t):
            q=-np.expm1(-m.H*t)/m.PD
            return float(np.clip((m.L[:j+1]-.07)/p,0,1)@binom.pmf(k,j,q))
        prev=0.
        v=0.
        for t in m.T:
            now=loss(t)
            v+=np.exp(-m.RATE*t)*(now-prev-.25*.01*(1-now))
            prev=now
        self.assertAlmostEqual(1e4*v,m.A[2,j],places=9)

    def test_static_and_calendar_checks_for_coherent_law(self):
        law=m.mixture(.33,1.45,.32,96)
        etl=np.stack([m.etl_operator(a,d)@law for a,d in zip(m.DET[:-1],m.DET[1:])],axis=1)
        self.assertGreaterEqual(etl.min(),0.)
        self.assertLessEqual(etl.max(),1.)
        self.assertGreaterEqual(np.diff(etl,axis=0).min(),-1e-12)
        self.assertLessEqual(np.diff(etl,axis=1).max(),1e-12)

    def test_gaussian_base_bootstrap_known_flat_correlation(self):
        rho=.34
        unscaled=m.gaussian_equity(rho)
        etl=np.diff(unscaled,axis=1)/np.diff(m.DET)
        mid=[]
        for j,c in enumerate(m.COUPONS):
            pp,ann=m.cashlegs(etl[:,j])
            mid.append(1e4*(pp-c*ann))
        fit=m.base_skew(mid)
        np.testing.assert_allclose([x["selected_rho"] for x in fit["nodes"]],rho,atol=2e-7)
        self.assertLess(max(np.abs(fit["audits"]["reprice_errors_bp"])),1e-5)

    def test_exact_and_band_feasibility_witnesses(self):
        mids=m.A@m.mixture(.33,1.45,.32,96)
        obj=(m.L>.30).astype(float)
        exact,_=m.interval(obj,mids,np.zeros_like(m.HALF))
        wider,laws=m.interval(obj,mids+m.NOISE)
        self.assertLessEqual(wider[0],exact[0])
        self.assertGreaterEqual(wider[1],exact[1])
        self.assertGreater(exact[1]-exact[0],.005)
        for p in laws:
            m.check(p,mids+m.NOISE)

    def test_constrained_fit_and_infeasibility(self):
        mids=m.A@m.mixture(.33,1.45,.32,96)+m.NOISE
        p,meta=m.regularized(mids,m.clayton(.15))
        m.check(p,mids)
        self.assertLess(meta["convex_objective_gap"],3e-5)
        # Clearly infeasible upper quote; never clip prices into apparent agreement.
        mids[-1]=11000.
        self.assertGreater(m.minimal_band_expansion(mids),1.)
        with self.assertRaises(ValueError):
            m.regularized(mids,m.clayton(.15))

if __name__=="__main__":
    unittest.main()
