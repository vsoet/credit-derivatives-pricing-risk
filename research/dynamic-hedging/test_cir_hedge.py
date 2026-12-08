import unittest
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
import cir_hedge as m

class Checks(unittest.TestCase):
    def test_cir_matches_riccati_and_survival_mass(self):
        u=np.arange(1,501)/100; eps=1e-5
        la,b,bp=m.cir(u)
        p,b1,_=m.cir(u+eps); q,b0,_=m.cir(u-eps)
        assert_allclose((b1-b0)/(2*eps),bp,atol=1e-9)
        assert_allclose((p-q)/(2*eps),-m.K*m.TH*b,atol=1e-9)
        s=np.exp(la-.02*b)
        from numpy.polynomial.legendre import leggauss
        x,w=leggauss(40)
        la,b,bp=m.cir(2.5*(1+x))
        integ=2.5*np.dot(w,np.exp(la-.02*b)*(m.K*m.TH*b+.02*bp))
        self.assertAlmostEqual(integ+s[-1],1.,places=13)
    def test_hw_initial_curve_and_money_market_identity(self):
        u=np.array([.2,1.0,5.])
        assert_allclose(m.df(0,u,0),np.exp(-m.F*u),atol=1e-14)
        # Analytic unconditional E[exp(-int_0^t r) P(t,T)] using the
        # joint Gaussian mgf, independently of the fitted curve formula.
        t=.7
        b=(1-np.exp(-m.A*u))/m.A
        varx=m.SR**2*(1-np.exp(-2*m.A*t))/(2*m.A)
        cov=.5*(m.SR/m.A)**2*(1-np.exp(-m.A*t))**2
        result=m.df(t,u,0)*np.exp(-m.F*t+.5*(b*b*varx+2*b*cov))
        assert_allclose(result,np.exp(-m.F*(t+u)),atol=1e-14)
    def test_par_deltas_and_signs(self):
        l,k,n,s,_=m.initial()
        v=m.marks(0,l,0.,1.,k)
        self.assertAlmostEqual(v[1],0,places=13)
        self.assertAlmostEqual(v[2],0,places=13)
        self.assertGreater(s,0); self.assertGreater(n,0)
        e=5e-6
        for axis in (0,1):
            x1=[l,0.]; x2=list(x1); x1[axis]+=e; x2[axis]-=e
            bump=m.marks(0,*x1,1.,k)[:3]-m.marks(0,*x2,1.,k)[:3]
            self.assertLess(abs(bump@[m.N,n,s]),1e-5)
    def test_exact_transition_and_crossing(self):
        l,k,*_=m.initial()
        z,x,b,idx,f=m.state_paths(36000,130,119,l)
        self.assertTrue((z>=0).all())
        self.assertAlmostEqual(z[-1].mean(),m.TH+(l-m.TH)*np.exp(-m.K*.5),delta=.00020)
        self.assertTrue(((f>=0)&(f<=1)).all())
        j=np.where(idx<=130)[0]; i=idx[j]
        la,B,_=m.cir(np.array(.5))
        prob=-np.expm1(la-l*B)
        self.assertGreater(len(j),0)
        self.assertAlmostEqual(len(j)/len(idx),prob,delta=4*np.sqrt(prob*(1-prob)/len(idx)))
        mass=.5*(z[1:]+z[:-1])/m.DAYS
        acc=mass.cumsum(axis=0)
        cross=acc[i-1,j]-mass[i-1,j]+(z[i-1,j]*f[j]+.5*(z[i,j]-z[i-1,j])*f[j]**2)/m.DAYS
        self.assertTrue(np.all(cross>=acc[i-1,j]-mass[i-1,j]))
        self.assertTrue(np.all(cross<=acc[i-1,j]))
    def test_coupon_jumps_are_paid_not_lost(self):
        l,k,*_=m.initial()
        e=1e-10
        a=m.marks(.25-e,l,0,1.01,k)
        b=m.marks(.25,l,0,1.,k)
        assert_allclose(a[:3]-b[:3],[m.CLN/4,-m.CDS/4,.01-k/4],atol=1e-8)
    def test_default_on_fill_day_cancels_unexecuted_order(self):
        steps=8;n=3
        l,k,*_=m.initial()
        z=np.full((steps+1,n),l)
        x=np.zeros_like(z); z[5]=.04; x[5]=.015
        b=np.exp(np.arange(steps+1)[:,None]*m.F/m.DAYS)*np.ones((1,n))
        with patch.object(m,"state_paths",return_value=(z,x,b,np.full(n,6),np.full(n,.5))):
            d, v=m.simulate(99,n,steps)
        # Close 5 decision was never filled at close 6; equal pathwise P&L, fees and jumps.
        for vvv in v[:5]:
            assert_allclose(vvv[:,2],vvv[:,3],atol=1e-8)
    def test_pending_order_executes_at_later_close_and_costs_reconcile(self):
        steps=9;n=2
        l,k,*_=m.initial()
        z=np.full((steps+1,n),l); x=np.zeros_like(z)
        z[5:]=.035; x[5:]=.015
        b=np.exp(np.arange(steps+1)[:,None]*m.F/m.DAYS)*np.ones((1,n))
        with patch.object(m,"state_paths",return_value=(z,x,b,np.full(n,7),np.full(n,.5))):
            d,v=m.simulate(99,n,steps)
        assert_allclose(v[0],v[1]-v[2])
        assert_allclose(v[4][:,3],.5)
        self.assertGreater(float(np.max(abs(v[3][:,3]-v[3][:,2]))),1.)
    def test_quad_accuracy_against_dense_nodes(self):
        l,k,*_=m.initial()
        orig=m.marks(.371,l,.027,1.002,k)
        x,w=np.polynomial.legendre.leggauss(48)
        with patch.object(m,"NODES",x),patch.object(m,"WEIGHTS",w):
            m.grid.cache_clear()
            dense=m.marks(.371,l,.027,1.002,k)
        m.grid.cache_clear()
        assert_allclose(orig,dense,atol=2e-12)
if __name__=="__main__":unittest.main()

