import copy
import json
import unittest
from pathlib import Path

from v2_calibrate import calibrate

DATA=Path(__file__).resolve().parents[1]/"data"


class TestCalibrationCLI(unittest.TestCase):
    def test_reference_quote_screen_and_default_method(self):
        config=json.loads((DATA/"v2_calibration_example.json").read_text())
        out=calibrate(DATA/"v2_quotes_example.csv",config)
        self.assertEqual(out["method"],"weighted_l2")
        self.assertEqual(out["fit"]["weighted_jacobian_rank"],3)
        self.assertEqual(len(out["rejected"]),4)
        self.assertTrue(all(x>0 for x in out["hazard_curve"]["levels_annual"]))

    def test_missing_mapping_and_insufficient_quotes_fail(self):
        config=json.loads((DATA/"v2_calibration_example.json").read_text())
        a=copy.deepcopy(config)
        del a["date_to_year_fraction"]["2029-12-20"]
        with self.assertRaisesRegex(ValueError,"explicit maturity mapping"):
            calibrate(DATA/"v2_quotes_example.csv",a)
        a=copy.deepcopy(config)
        a["reference"]="Birch"
        with self.assertRaisesRegex(ValueError,"eligible mapped quotes"):
            calibrate(DATA/"v2_quotes_example.csv",a)


if __name__=="__main__":
    unittest.main()
