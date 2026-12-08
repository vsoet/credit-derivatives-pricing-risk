import csv,json,unittest
from pathlib import Path
import numpy as np
from numpy.testing import assert_allclose
from scipy.integrate import solve_ivp
import jcir_recovery as j

class Tests(unittest.TestCase):
    def test_no_jump_affine_formula_agrees_with_original(self):
        u=np.arange(1,21)/4
        loga,b,_=j.old.cir(u)
        a,bb,_,_=j.coeff(u,0,0,j.JUMP_MEAN)
        assert_allclose(a,loga,atol=2e-13)
        assert_allclose(bb,b,atol=2e-13)
    def test_jump_transform_and_terminal_derivative_against_ode(self):
        z=.013;xi=j.EXPO;eta=j.JUMP_MEAN;theta=j.TH-xi*eta/j.K
        for b in (0.,j.RB):
            def ode(t,ab):
                a,B,v,d=ab
                return [-j.K*theta*B-xi*eta*B/(1+eta*B),
                        1-j.K*B-.5*j.SIG**2*B*B,
                        -(j.K*theta+xi*eta/(1+eta*B)**2)*d,
                        (-j.K-j.SIG**2*B)*d]
            times=np.arange(1,21)/4
            q=solve_ivp(ode,(0,5),[0,b,0,1.],rtol=1e-11,atol=1e-13,t_eval=times)
            assert_allclose(np.array(j.coeff(times,b,xi,eta)),q.y,atol=1e-9)
            if b>0:
                eps=1e-4
                p=j.surv(j.coeff(times,b+eps,xi,eta),z)
                m=j.surv(j.coeff(times,b-eps,xi,eta),z)
                assert_allclose(j.dens(j.coeff(times,b,xi,eta),z),-(p-m)/(2*eps),atol=2e-10)
    def test_mass_and_beta_marginal_normalization(self):
        b=j.Book(j.EXPO)
        _,u,w,_=j.old.grid(0.)
        u0=j.dens(j.coeff(u,0,b.xi,j.JUMP_MEAN),b.l0)
        ub=j.dens(j.coeff(u,j.RB,b.xi,j.JUMP_MEAN),b.l0)
        assert_allclose(w@u0,1-j.surv(j.coeff(5,0,b.xi,j.JUMP_MEAN),b.l0),atol=1e-11)
        assert_allclose((w@ub)/(w@u0),b.m,atol=1e-11)
        for rr in (.1,.3,.76):
            cond=j.recovery_cdf(rr,b.gamma*(ub/u0-b.m))
            assert_allclose((w*u0)@cond/(w@u0),6*rr**2-8*rr**3+3*rr**4,atol=1e-12)
    def test_recovery_draw_is_monotone_and_supported(self):
        b=j.Book(j.EXPO)
        l=np.linspace(0,1,500)
        r=j.recovery(np.full(500,.6),l,b.m,b.gamma)
        assert_allclose(j.recovery_cdf(r,b.gamma*(np.exp(-j.RB*l)-b.m)),.6,atol=6e-12)
        self.assertTrue(np.all(np.diff(r)<=1e-11))
        self.assertLess(r[499],r[0])
    def test_swap_is_par_and_fixed_cds_matches_coupon(self):
        b=j.Book(j.EXPO)
        marks=b.mark(0.,b.l0,0.,1.)
        self.assertAlmostEqual(marks[1],0,places=12)
        self.assertAlmostEqual(marks[3],0,places=12)
    def test_same_index_cancels_recovery_and_basis_is_unspanned(self):
        b=j.Book(j.EXPO);n=9
        rs=np.linspace(.01,.99,n)
        accr=np.linspace(.001,.249,n)
        h=np.full((n,5),1234567.)
        a=j.cash_at_default(b.strike,h,accr,rs,rs)
        d=j.cash_at_default(b.strike,h,accr,np.full(n,.25),np.full(n,.25))
        assert_allclose(a[:,2],d[:,2],atol=2e-8)
        assert_allclose(a[:,1]-d[:,1],j.N*(rs-.25),atol=2e-8)
        proxy=np.full(n,.29)
        f=j.cash_at_default(b.strike,h,accr,rs,proxy)
        assert_allclose(f[:,3]-a[:,2],j.N*(rs-proxy),atol=2e-8)
    def test_jump_paths_and_drift(self):
        b=j.Book(j.EXPO)
        x,_,_,_,_,_,_,_,jumps=j.paths(b,5000,j.DAYS,942,True)
        e=j.TH+(b.l0-j.TH)*np.exp(-j.K)
        self.assertGreater(sum(map(len,jumps.values())),900)
        self.assertLess(abs(x[-1].mean()-e),4*x[-1].std()/np.sqrt(len(x[-1])))
        self.assertTrue((x>=0).all())
        self.assertTrue(all(after>before>=0 for ev in jumps.values() for q,t,before,after in ev))
    def test_crossing_inverts_linear_intensity(self):
        a=np.array([.01,.03,.04]); d=np.array([.02,-.025,0.])
        time=np.array([.17,.86,.5])
        assert_allclose(j.root(a,d,a*time+.5*d*time*time),time)
    def test_verified_cohort_basis_identity(self):
        p=Path("results/forced_jcir_paths.csv")
        if not p.exists():self.skipTest("run main experiment")
        with p.open(newline="",encoding="utf-8") as f:
            entries=list(csv.DictReader(f))
        a,b=entries[2::5],entries[3::5]
        assert_allclose([float(bb["default_gap_usd"])-float(aa["default_gap_usd"]) for aa,bb in zip(a,b)],
                        [j.N*(float(aa["note_recovery"])-float(aa["alternative_recovery"])) for aa in a],
                        atol=5e-9,rtol=1e-12)

if __name__=="__main__":unittest.main()

