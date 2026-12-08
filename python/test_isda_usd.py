"""Regression tests for the dated SOFR converter and frozen official rows."""
from datetime import date
import unittest

from isda_audit import FIXTURE, audit
from isda_usd import NYM, add_months, advance, cds_periods, convert, mod_following, ois_bootstrap


class OfficialGridTest(unittest.TestCase):
    @unittest.skipUnless(FIXTURE.is_file(), "Optional official reference fixture not supplied")
    def test_official_cases_and_all_gates(self):
        report = audit()
        self.assertEqual([x["row"] for x in report["cases"]],
                         [4, 598, 601, 1195, 5974, 6568, 6571, 7165])
        self.assertTrue(all(report["gates"].values()), report["gates"])

    def test_holiday_moves_the_coupon_boundary(self):
        trade, end = date(2022,6,21), date(2023,6,20)
        start, settle, schedule = cds_periods(trade,end)
        self.assertEqual(start,date(2022,6,22))
        self.assertEqual(settle,date(2022,6,24))
        self.assertEqual(schedule[0][0],date(2022,6,21))
        self.assertEqual(schedule[-1][1],date(2023,6,21))
        self.assertEqual(schedule[-1][2],date(2023,6,20))
        self.assertEqual(cds_periods(trade,end,frozenset())[2][0][0], date(2022,6,20))

    def test_mod_following_and_month_addition(self):
        self.assertEqual(mod_following(date(2022,7,31),NYM),date(2022,7,29))
        self.assertEqual(add_months(date(2024,1,31),1),date(2024,2,29))
        self.assertEqual(advance(date(2022,6,17),2,NYM),date(2022,6,22))

    def test_coupon_equal_to_conventional_spread_has_zero_clean_upfront(self):
        trade, end = date(2022,6,21), date(2023,6,20)
        discount = ois_bootstrap(trade,[(1,.015),(12,.03),(24,.03)])
        q=convert(trade,end,discount,.01,.01,.4,1e7)
        self.assertAlmostEqual(q["upfront"],0,14)
        self.assertAlmostEqual(q["cash"],-q["accrued"],7)

    def test_unadjusted_maturity_controls_last_observation(self):
        trade,end = date(2022,6,21),date(2026,6,20)  # Saturday.
        _,_,periods=cds_periods(trade,end,NYM)
        self.assertEqual(periods[-1][1],date(2026,6,21))
        self.assertEqual(periods[-1][2],date(2026,6,22))


if __name__ == "__main__":
    unittest.main()
