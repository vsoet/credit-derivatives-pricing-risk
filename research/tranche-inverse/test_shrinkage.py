"""Invariants and cross-checks for correlation estimators and paired credit losses."""
import unittest
import numpy as np
from scipy.special import ndtri
from shrinkage import truth, sample_input, mp_clip, lw, root, loss_paths, payoffs, run


class ShrinkageTests(unittest.TestCase):
    def test_truth(self):
        for n in (50,125):
            r,p=truth(n)
            np.testing.assert_allclose(np.diag(r),1.)
            self.assertGreater(np.linalg.eigvalsh(r).min(),0)
            self.assertAlmostEqual(p.mean(),.08)
            self.assertEqual(len(np.unique(p)),n)

    def test_rank_deficiency_and_psd(self):
        rng=np.random.default_rng(19)
        t,n=36,50
        z,s=sample_input(rng.standard_normal((t,n)))
        m,d=mp_clip(s,t)
        w,a=lw(z,s)
        self.assertEqual(d["sample_nullity"],n-t+1)
        self.assertAlmostEqual(d["mp_edge"],(1+np.sqrt(n/(t-1)))**2)
        for r in (s,m,w):
            np.testing.assert_allclose(np.diag(r),1.)
            np.testing.assert_allclose(root(r) @ root(r),r,atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(m).min(),0)
        self.assertGreater(np.linalg.eigvalsh(w).min(),0)
        self.assertGreaterEqual(a,0)
        self.assertLessEqual(a,1)

    def test_independent_lw_formula(self):
        # Direct sum of outer-product estimation errors, no analytic shortcut.
        rng=np.random.default_rng(987)
        z,s=sample_input(rng.normal(size=(31,8)) @ root(truth(50)[0][:8,:8]))
        n=len(z)
        beta=sum(float(np.sum((np.outer(v,v)-s)**2)) for v in z)/n**2
        delta=np.sum((s-np.eye(s.shape[0]))**2)
        _,w=lw(z,s)
        self.assertAlmostEqual(w,min(1.,beta/delta),places=13)

    def test_clipping_keeps_spike_and_clips_bulk(self):
        # Equicorrelation gives one spike and a flat bulk; it is a fixed point.
        r=np.full((20,20),.2)
        np.fill_diagonal(r,1.)
        m,d=mp_clip(r,100)
        self.assertEqual(d["mp_retained_count"],1)
        np.testing.assert_allclose(r,m,atol=1e-12)

    def test_path_payoffs_boundary_and_root_coupling(self):
        r,p=truth(50)
        z=np.random.default_rng(170).standard_normal((2000,50))
        k=loss_paths(z,r,p)
        np.testing.assert_array_equal(k,np.sum(z@root(r)<=ndtri(p),axis=1))
        data=payoffs(np.array([0,12,25,26,50]),50)
        np.testing.assert_allclose(data[:,0],[0.,0.,1.,1.,1.],atol=1e-12)
        np.testing.assert_array_equal(data[:,1],[0.,0.,0.,1.,1.])

    def test_small_replay_and_common_reference(self):
        x=run(2,200,892,(50,))
        self.assertEqual(x,run(2,200,892,(50,)))
        self.assertEqual(len(x["summary"]),6)
        for j in (1,2):
            rows=[r for r in x["trials"] if r["repeat"]==j]
            self.assertEqual(len(set(r["oracle_senior_etl_bp"] for r in rows)),1)
            self.assertEqual(len(set(r["oracle_p_loss_gt_30_pct"] for r in rows)),1)


if __name__=="__main__":
    unittest.main()
