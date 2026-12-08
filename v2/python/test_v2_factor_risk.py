import unittest

import numpy as np

from v2_factor_risk import (COST, MAX_SCALE, REGIMES, default_cash, fit_hedge,
                            pnl_result, simulate, tail_metrics)
from v2_portfolio import Position


class TestFactorRisk(unittest.TestCase):
    def test_determinism_and_common_scenarios(self):
        positions=[Position("a","CLN",5.,1e6,"Aster",.04),
                   Position("b","CLN",3.,650000.,"Birch",.05),
                   Position("ha","CDS",5.,1e6,"Aster",.01),
                   Position("hb","CDS",5.,525000.,"Birch",.02),
                   Position("sb","CDS",1.,-80000.,"Birch",.02),
                   Position("rate","ZCB",4.,-400000.)]
        x,flags,r=simulate(positions,64,1628,REGIMES[0])
        y,_,_=simulate(positions,64,1628,REGIMES[0])
        self.assertTrue(np.array_equal(x,y))
        self.assertEqual(flags.shape,(64,2))
        self.assertEqual(len(r),64)
        w,_,_=fit_hedge(x)
        self.assertTrue((w>=0).all() and (w<=MAX_SCALE).all())
        self.assertTrue(np.allclose(pnl_result(x,w)-pnl_result(x,np.zeros(4)),x[:,2:]@w-COST@w))
        self.assertEqual(default_cash(positions[4]),-60000.)

    def test_tail_is_positive_loss_convention(self):
        x=np.arange(-100.,0.)
        metrics=tail_metrics(x)
        self.assertEqual(metrics["var95_loss"],96)
        self.assertEqual(metrics["expected_shortfall95_loss"],98)


if __name__=="__main__":
    unittest.main()
