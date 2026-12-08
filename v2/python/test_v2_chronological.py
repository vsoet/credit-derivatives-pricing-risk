import unittest

import numpy as np

from v2_chronological import INITIAL_CASH, dirty, ledger, pay
from v2_portfolio import BASE_RATES, TRUE_HAZARD, Position


class TestChronologicalLedger(unittest.TestCase):
    def test_expiry_coupon_and_default_are_mutually_exclusive(self):
        p=Position("short","CDS",1.,-80000.,"Birch",.02)
        self.assertEqual(pay(12,p,[True,True],[False,False]),400.)
        self.assertEqual(pay(12,p,[True,True],[False,True]),-59600.)
        self.assertEqual(pay(13,p,[True,True],[False,True]),0.)
        self.assertEqual(dirty(1.,p,BASE_RATES,tuple(TRUE_HAZARD.values()),[True,True]),0.)

    def test_self_financing_and_lagged_signal(self):
        n=3
        prices=np.ones((n,6))*100
        flows=np.zeros_like(prices)
        live=np.ones_like(prices,dtype=bool)
        borrow=cost=np.ones(n)
        signals=np.zeros((n,3))
        a=(prices,flows,live,borrow,cost,signals)
        fixed,fee,_,error=ledger(a,"fixed")
        np.testing.assert_allclose(fixed,INITIAL_CASH-fee)
        self.assertEqual(error,0.)
        changed=signals.copy()
        changed[-1]=[1,1,.025]
        np.testing.assert_array_equal(ledger(a,"lagged")[0],ledger((*a[:-1],changed),"lagged")[0])


if __name__=="__main__":
    unittest.main()
