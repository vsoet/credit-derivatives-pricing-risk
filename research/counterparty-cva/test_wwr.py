import unittest,json,math
from pathlib import Path
import numpy as np
from numpy.testing import assert_allclose
import wwr as w

def exp_weighted_density(curve,bump):
    ans=0.
    for a,b,h in zip([0,1,3],w.TENORS,curve.levels):
        ans+=h*math.exp(-curve.H(a)-bump*a)*(-math.expm1(-(h+bump)*(b-a)))/(h+bump)
    return ans

class CVATests(unittest.TestCase):
    def test_clean_reconciles_v1_and_lag_is_discounted(self):
        c=w.Curve()
        pr,an=w.price_clean(c,0.)
        self.assertAlmostEqual(pr/an*1e4,94.97309205247,places=7)
        self.assertAlmostEqual(pr,w.LGD*exp_weighted_density(c,w.RATE),places=14)
        p2,a2=w.price_clean(c,10/w.DAYS)
        self.assertAlmostEqual(p2/pr,math.exp(-w.RATE*10/w.DAYS),places=14)
        self.assertLess(a2,an)
    def test_independent_order_and_unpaid_closed_form(self):
        c=w.Curve(); lag=10/w.DAYS
        m=w.Model(c,0.,"gaussian",lag)
        mass=(1-math.exp(-w.DEALER*lag))*exp_weighted_density(c,w.DEALER)
        self.assertAlmostEqual(m.pending_mass,mass,places=13)
        self.assertAlmostEqual(m.joint5,c.pd(5.)*(1-math.exp(-w.DEALER*5)),places=13)
        live,pending=m.cva(0.)
        v=(1-w.REC)*w.LGD*math.exp(-w.RATE*lag)
        self.assertAlmostEqual(pending,v*(1-math.exp(-w.DEALER*lag))*exp_weighted_density(c,w.RATE+w.DEALER),places=13)
        self.assertAlmostEqual(live+pending,v*(exp_weighted_density(c,w.RATE)-math.exp(-w.DEALER*lag)*exp_weighted_density(c,w.RATE+w.DEALER)),places=13)
    def test_quadrature_matches_direct_conditional_density(self):
        c=w.Curve()
        ts=np.array([.013,.115,.39,.891,1.7,2.1,3.3,4.81,4.999])
        for rho in (0.,.7,.95):
            p,a=w.conditional_legs(ts,c,rho,"gaussian",10/w.DAYS,24)
            x,y=w.positive_leg_oracle(c,rho,"gaussian",10/w.DAYS,ts,n=96)
            assert_allclose(p,x,atol=3e-8)
            assert_allclose(a,y,atol=3e-8)
    def test_full_recovery_zero_and_no_lag_no_pending(self):
        for fam in ("gaussian","student_t"):
            m=w.Model(w.Curve(),.85,fam,0.)
            self.assertEqual(m.cva(m.par,rec=1.),(0.,0.))
            self.assertEqual(m.cva(m.par)[1],0.)
            self.assertAlmostEqual(m.price(m.par,rec=1.),0.,places=14)
    def test_joint_order_and_full_pay_are_disjoint(self):
        for fam in ("gaussian","student_t"):
            m=w.Model(w.Curve(),.95,fam,30/w.DAYS)
            self.assertGreater(m.pending_mass,0.)
            self.assertGreater(m.default_full_pay_mass,0.)
            self.assertLess(m.pending_mass+m.default_full_pay_mass,m.curve.pd(5.))
            self.assertLessEqual(m.joint5,m.curve.pd(5.))
            self.assertAlmostEqual(sum(m.cva(m.par)), -m.price(m.par), places=14)
    def test_widening_refits_all_quotes(self):
        c,q=w.wider_curve(w.Curve())
        assert_allclose([np.divide(*w.price_clean(c,0,maturity=t)) for t in w.TENORS],q,atol=2e-13)
    def test_same_marginals_with_stress_and_fair_root(self):
        a=w.Model(w.Curve(),0.,"gaussian",10/w.DAYS)
        b=w.Model(w.Curve(),.7,"gaussian",10/w.DAYS)
        rec=b.record()
        self.assertEqual(a.par,b.par)
        self.assertAlmostEqual(b.price(rec["risky_fair_running_bp"]/1e4),0,places=13)
        self.assertGreater(rec["cva_upfront_bp"],a.record()["cva_upfront_bp"])
        self.assertLess(rec["risky_fair_running_bp"],rec["clean_par_bp"])
    def test_saved_quadrature_and_monte_carlo(self):
        f=Path(__file__).resolve().parent/"results/summary.json"
        if not f.is_file():self.skipTest("generate main study first")
        d=json.loads(f.read_text())
        self.assertEqual(len(d["scenarios"]),72)
        self.assertLess(d["max_refinement_delta_upfront_bp"],.03)
        for r in d["monte_carlo_checks"].values():
            ref=next(x for x in d["scenarios"] if x["copula"]=="gaussian" and x["settlement_days"]==10 and x["rho"]==r["rho"])
            self.assertLess(abs(r["cva_bp"]-ref["cva_upfront_bp"]),4*r["se_bp"]+.02)
if __name__=="__main__":unittest.main()

