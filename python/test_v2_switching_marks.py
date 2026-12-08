import unittest

from cds import StepCurve, quarterly
from v2_cds_counterparty import replacement_value
from v2_netting_risk import audit as prior_audit
from v2_switching_marks import audit, marks_backward


class SwitchingMarksTests(unittest.TestCase):
    def test_no_switching_matches_continuous_flat_oracle(self):
        q, h, r = .01, (.018,.055), .03
        v=marks_backward(5.,q,h,entry=0.,persistence=1.)
        for d in (0,1,6,29,62,63,64,1258,1259):
            for s,hazard in enumerate(h):
                want=replacement_value(d/252,quarterly(5.),StepCurve((5.,),(r,)),
                                       StepCurve((5.,),(hazard,)),q,.4)
                self.assertAlmostEqual(v[d][s], want, 13)
        self.assertEqual(v[-1],(0.,0.))

    def test_equal_hazards_make_transitions_irrelevant(self):
        a=marks_backward(1.,.012,(.04,.04))
        b=marks_backward(1.,.012,(.04,.04),entry=1,persistence=0)
        self.assertLess(max(abs(x-y) for x0,y0 in zip(a,b) for x,y in zip(x0,y0)),1e-14)

    def test_switch_once_matches_independent_piecewise_curve_mix(self):
        # A calm name switches on day 61 with probability 20%. There is no
        # subsequent switch before day 63 maturity.
        q,h0,h1,t,T=.01,.016,.054,60/252,.25
        a=marks_backward(T,q,(h0,h1))
        rate=StepCurve((T,),(.03,))
        stay=replacement_value(t,quarterly(T),rate,StepCurve((T,),(h0,)),q,.4)
        switch=replacement_value(t,quarterly(T),rate,StepCurve((61/252,T),(h0,h1)),q,.4)
        self.assertAlmostEqual(a[60][0],.8*stay+.2*switch,14)

    def test_frozen_arm_matches_original_tree(self):
        new=audit()["rows"]
        old=prior_audit()["arms"]
        for row in (x for x in new if x["mark_model"]=="frozen_regime"):
            gap=row["lag_business_days"]
            key="net_no_vm" if row["policy"]=="net_no_vm" else "net_lagged_vm"
            for original,value in (("independent",row["independent_loss_usd"]),
                                   ("wrong_way",row["dependent_loss_usd"])):
                reference=next(r for r in old[original]["results"] if r["closeout_lag_business_days"]==gap)
                self.assertAlmostEqual(value,reference["expected_discounted_loss_usd"][key],11)

    def test_matched_arm_matches_each_initial_mark(self):
        self.assertLess(audit()["max_initial_trade_match_error_usd"],1e-7)