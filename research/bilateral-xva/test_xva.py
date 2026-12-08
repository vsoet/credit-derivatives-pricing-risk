import unittest
import numpy as np
from scipy.integrate import quad
import xva as x

def arr(*x): return np.array(x,dtype=float)
def close(a,b): np.testing.assert_allclose(a,b,rtol=1e-11,atol=1e-8)

class Audit(unittest.TestCase):
    def test_calibration_against_continuous_integration(self):
        prot=ann=0.
        for k in range(20):
            a,b=k/4,(k+1)/4
            h=.01 if a<1 else (.015 if a<3 else .02)
            density=lambda u: h*np.exp(-x.RATE*u-x.hazard_integral(u))
            prot+=.60*quad(density,a,b,epsabs=1e-13)[0]
            ann+=.25*np.exp(-x.RATE*b-x.hazard_integral(b))+quad(lambda u:(u-a)*density(u),a,b)[0]
        self.assertLess(abs(-x.LONG.coupon-prot/ann)*1e4,.01)
        close(x.NOTE.mark[0,0],x.N)
        close(x.LONG.mark[0,0],0.)
        self.assertEqual(x.LONG.mark[0,-1],0.)

    def test_signal_no_leak_and_independent_quadrature(self):
        self.assertEqual(x.state(np.array([x.REVEAL-1]),np.array([True]))[0],0)
        self.assertEqual(x.state(np.array([x.REVEAL]),np.array([True]))[0],1)
        self.assertTrue(np.all(x.MASS[:,1:]>0))
        close((x.MASS[1]+x.MASS[2])/2,x.MASS[0])
        self.assertLess(np.max(np.abs(np.cumsum(x.reference_mass(96)-x.MASS,axis=1))),1e-9)
        for c in (x.NOTE,x.LONG,x.SHORT):
            close((c.mark[1]*x.SURV[1]+c.mark[2]*x.SURV[2])/2,c.mark[0]*x.SURV[0])

    def test_copula_marginals_and_invalid_matrix(self):
        draw=np.random.default_rng(7959).normal(size=(150000,4))
        for rho in (0.,.7):
            r,d,i,s=x.copula(draw,rho)
            close_rates=[1-np.exp(-.08),1-np.exp(-.125),1-np.exp(-.09)]
            for times,p in zip((r,d,i),close_rates):
                self.assertLess(abs(np.mean(times<=5)-p),.002)
            self.assertGreater((r[~s]>5).mean(),(r[s]>5).mean())
        with self.assertRaises(ValueError):
            x.copula(draw[:2],.98,.8,-.8)

    def test_path_gap_cash_counted_once(self):
        start=np.array([x.Q-3]); ref=np.array([x.Q+2]); end=np.array([x.Q+6])
        v=x.LONG.window(start,end,ref,np.array([True]))
        close(v,x.D[x.Q]*x.LONG.cash[x.Q]+x.D[ref]*x.LONG.payout[ref])
        # On coupon date itself default cash replaces premium entirely.
        d=np.array([x.Q])
        close(x.LONG.window(start,end,d,np.array([False])),x.D[d]*x.LONG.payout[d])

    def test_default_priority_recovered_on_correct_side(self):
        csa=x.CASES[2]
        r=arr(2.5,2.5,2.5)
        dealer=arr(2.48,4.,3.)
        issuer=arr(4.,2.48,4.)
        m=x.simulate(csa,r,dealer,issuer,np.ones(3,dtype=bool))
        self.assertGreater(m["cva"][0],0.)
        self.assertEqual(m["cva"][1],0.)
        self.assertEqual(m["cva"][2],0.)
        self.assertEqual(m["cds_dva"][0],0.)
        self.assertGreater(x.note_effects(r,issuer,np.ones(3,dtype=bool))[0][1],0.)
        self.assertEqual(x.note_effects(r,issuer,np.ones(3,dtype=bool))[0][0],0.)

    def test_asymmetric_vm_signed_im(self):
        c=x.CASES[3]
        close(x.vm_target(arr(-30000,-5000,5000,30000),c),arr(-20000,0,0,15000))
        p,n=x.residual(arr(50,-50,8),arr(10,-10,30),20,15)
        close(p,arr(20,0,0)); close(n,arr(0,25,7))

    def test_funding_single_path_no_party_default(self):
        c=x.CASES[6]
        r,d,i=arr(6),arr(7),arr(8)
        m=x.simulate(c,r,d,i,np.array([True]))
        self.assertEqual(m["cva"][0],0.)
        self.assertEqual(m["cds_dva"][0],0.)
        close(m["im_funding_cost"],c.im_post*x.IM_COST*x.INT[x.T])
        close(x.note_effects(r,i,np.array([True]))[1],x.N*x.NOTE_BENEFIT*x.INT[x.T])
        # Independent loop for daily margin funding charges.
        expected=0.
        for j in range(x.T):
            v=x.BOOK[:,0 if j<x.REVEAL else 1,j].sum()
            expected+=(-x.VM_COST*min(v,0)-x.VM_BENEFIT*max(v,0))*(x.INT[j+1]-x.INT[j])
        close(m["vm_fva_cost"],expected)

    def test_mpor_revalues_not_just_settlement_discount(self):
        r=arr(2.03); d=arr(2.); i=arr(6.); stress=np.array([True])
        same=x.simulate(x.CASES[5],r,d,i,stress)
        ten=x.simulate(x.CASES[6],r,d,i,stress)
        self.assertLess(same["cva"][0],1000.)  # same-day signal revelation can still move the mark
        self.assertGreater(ten["cva"][0],100000)
        close(ten["cva"],ten["ref_in_mpor_cva"])

    def test_netting_and_reuse_pathwise(self):
        r,d,i,s=x.copula(np.random.default_rng(9).normal(size=(20000,4)),.7)
        gross,_,net,*_=x.CASES
        a=x.simulate(gross,r,d,i,s); b=x.simulate(net,r,d,i,s)
        for k in ("cva","cds_dva"):
            self.assertTrue(np.all(b[k]<=a[k]+1e-8))
        a=x.simulate(x.CASES[6],r,d,i,s); b=x.simulate(x.CASES[8],r,d,i,s)
        close(a["cva"],b["cva"]); close(a["cds_dva"],b["cds_dva"])
        self.assertGreater(np.sum(b["vm_fva_cost"]),np.sum(a["vm_fva_cost"]))

    def test_experiment_identity(self):
        rows=x.experiments(4000,333)
        self.assertEqual(len(rows),30)
        for r in rows:
            close(r["issuer_book_adjustment_usd"],-r["cva_usd"]+r["cds_dva_usd"]+
                  r["issuer_cln_dva_usd"]-r["net_funding_cost_usd"])
            self.assertGreaterEqual(r["cva_usd"]+1e-10,r["ref_in_mpor_cva_usd"])

if __name__=="__main__":
    unittest.main()
