import math
import unittest

from v2_netting_risk import (HORIZON, audit, conditional_defaults, state, tree)


class WrongWayTests(unittest.TestCase):
    def test_probability_mass_and_daily_marginal(self):
        leaves = list(tree())
        h,w = zip(*leaves)
        self.assertAlmostEqual(sum(w),1)
        curves=[]
        for scale in (1,4):
            a,b,e,_=conditional_defaults(h,w,scale)
            self.assertEqual(len(a),HORIZON)
            self.assertLess(e,1e-15)
            self.assertAlmostEqual(sum(b)+sum(map(sum,a)),1,13)
            curves.append(list(map(sum,a)))
        self.assertLess(max(abs(p-q) for p,q in zip(*curves)),1e-15)

    def test_intensity_does_not_look_at_future_regime(self):
        leaves = [(h,p) for h,p in tree() if p>0]
        h,w = zip(*leaves)
        a,_,_,_=conditional_defaults(h,w,4)
        for day,col in enumerate(a,1):
            masks={}
            for history,p,c in zip(h,w,col):
                path=tuple(state(d,history) for d in range(1,day+1))
                value=c/p
                self.assertTrue(math.isclose(value,masks.setdefault(path,value),rel_tol=1e-12))

    def test_risk_reconciliation_and_direction_in_frozen_example(self):
        arms=audit()["arms"]
        flat, coupled=arms["independent"],arms["wrong_way"]
        self.assertGreater(coupled["fraction_of_defaults_in_stress"],flat["fraction_of_defaults_in_stress"])
        self.assertAlmostEqual(flat["default_probability"],coupled["default_probability"],13)
        for row in flat["results"]+coupled["results"]:
            pv=row["expected_discounted_loss_usd"]
            self.assertLessEqual(pv["net_lagged_vm"],pv["net_no_vm"])
            self.assertLessEqual(pv["net_no_vm"],pv["separate_no_vm"])
