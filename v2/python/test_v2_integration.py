import tempfile
import unittest
from datetime import date
from pathlib import Path

from v2_integration import exact_tenor, group_quotes, run, write_fixture


class TestV2Integration(unittest.TestCase):
    def test_end_to_end_two_name_with_nonflat_discounting(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"fixture.csv"
            write_fixture(path)
            result=run(path)
        self.assertEqual(len(result["known_truth_positions"]),6)
        self.assertEqual(len(result["quote_snapshot"]["accepted"]),14)
        self.assertEqual(result["quote_snapshot"]["reason_counts"],{"future_timestamp":1})
        self.assertLess(result["nonflat_par_engine_max_error_bp"],1e-10)
        for fit in result["fits_by_method"].values():
            self.assertEqual(set(fit["fits"]),{"Aster","Birch"})
            self.assertTrue(all(f["weighted_jacobian_rank"]==4 for f in fit["fits"].values()))

    def test_refuse_to_silently_price_an_incomplete_book(self):
        with self.assertRaisesRegex(ValueError,"Insufficient quote coverage"):
            group_quotes({"accepted":[]})
        with self.assertRaisesRegex(ValueError,"anniversaries"):
            exact_tenor(date(2030,11,20))


if __name__=="__main__":
    unittest.main()
