"""Contract tests for declared-set netting, explicit default sequencing and cash VM."""
import math
import unittest

from v2_netting import MarginTerms, audit, closeout


class CloseoutTests(unittest.TestCase):
    def test_hand_oracle_all_variants(self):
        cases = audit()["cases"]
        self.assertEqual(cases["single_set_lagged_vm"]["settlement_log"], ((1,10000),(2,25000)))
        self.assertEqual(cases["single_set_reversal_lagged_vm"]["collateral_returned"], 25000)

    def test_zero_lag_perfect_vm_still_freezes_before_default(self):
        result = closeout([[70], [90], [100], [140]], default_day=2, close_day=3,
                          recovery=0, terms=MarginTerms())
        self.assertEqual(result.collateral_held, 90)
        self.assertEqual(result.default_loss, 50)

    def test_threshold_mta_and_returns(self):
        result = closeout([[30], [36], [14], [12], [19]], default_day=4, close_day=4,
                          recovery=0, terms=MarginTerms(10, 10))
        self.assertEqual(result.settlement_log, ((0, 20),(2, 4)))
        self.assertEqual(result.default_loss, 15)
        at_boundary = closeout([[20], [0]], default_day=1, close_day=1, recovery=0,
                               terms=MarginTerms(10, 10))
        self.assertEqual(at_boundary.collateral_returned, 10)

    def test_offset_separate_vs_net_and_trade_order(self):
        for a,b in [(40,-50),(50,-40),(10,20),(-10,-15)]:
            def one(m):
                return closeout([m], default_day=0, close_day=0, recovery=.5)
            x, y = one([a,b]), one([b,a])
            self.assertEqual(x, y)
            self.assertLessEqual(x.default_loss, one([a]).default_loss+one([b]).default_loss)

    def test_no_lookahead_after_default(self):
        def run(middle):
            return closeout([[20],[40],middle,[50]], default_day=1, close_day=3,
                            recovery=1, terms=MarginTerms())
        x = run([60])
        self.assertEqual(x, run([100000]))
        self.assertEqual(x.default_loss, 0)
        self.assertEqual(x.collateral_applied + x.collateral_returned, x.collateral_held)
        self.assertEqual(x.collateral_applied + x.unsecured_exposure, max(x.net_mark, 0))

    def test_invalid(self):
        for term in [(0, 0, 1, 2), (-1, 0, 1, 0), (0,0,1.0,0)]:
            with self.assertRaises(ValueError):
                MarginTerms(*term)
        for marks, default, end, recovery in [
            ([[1],[math.nan]],0,1,.2), ([[1],[]],0,1,.2), ([],0,0,.2),
            ([[1]],0,0,1.2), ([[1]],1,0,.2)
        ]:
            with self.assertRaises(ValueError):
                closeout(marks, default_day=default, close_day=end, recovery=recovery)
