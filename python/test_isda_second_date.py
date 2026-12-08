"""External second-date validation; production converter must not need adjustment."""
import unittest

from isda_audit_second_date import FIXTURE, audit


class SecondDateBenchmarkTest(unittest.TestCase):
    @unittest.skipUnless(FIXTURE.is_file(), "Optional official reference fixture not supplied")
    def test_every_gate_and_preselected_row(self):
        report = audit()
        self.assertEqual(report["trade_date"], "2022-06-22")
        self.assertEqual(report["sofr_spot_date"], "2022-06-24")
        self.assertEqual([c["row"] for c in report["cases"]],
                         [4, 598, 601, 1195, 5974, 6568, 6571, 7165])
        self.assertTrue(all(report["gates"].values()), report["gates"])


if __name__ == "__main__":
    unittest.main()
