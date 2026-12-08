import csv
import tempfile
import unittest
from pathlib import Path

from v2_quote_input import FIELDS, to_utc, validate


class TestQuoteInput(unittest.TestCase):
    def test_asof_duplicate_missing_and_future(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"quotes.csv"
            def row(t,name="A",bid="40",ask="44",typ="PAR_SPREAD_BP"):
                return (t,name,"USD","SENIOR","2030-12-20",typ,"AUDIT_USD",
                        bid,ask,"0.4","fixture","synthetic")
            with file.open("w",newline="",encoding="utf-8") as stream:
                w=csv.writer(stream)
                w.writerow(FIELDS)
                w.writerows([
                    row("2026-12-07T09:00:00Z"),
                    row("2026-12-07T11:00:00+01:00"),
                    row("2026-12-07T14:00:00Z"),
                    row("2026-12-06T10:00:00Z","B"),
                    row("2026-12-07T08:00:00Z","C"),
                    row("2026-12-07T10:00:00Z","C"),
                    row("2026-12-07T11:00:00+01:00","C",bid="41"),
                    row("2026-12-07T10:00:00Z","D",bid="47"),
                    row("2026-12-07T10:00:00Z","E",ask=""),
                    row("2026-12-07T10:00:00Z","A",bid="-1",ask="-.5",typ="CLEAN_UPFRONT_PCT"),
                    row("2026-12-07T10:00:00","F"),
                ])
            result=validate(file,to_utc("2026-12-07T12:00:00Z"),5)
            self.assertEqual(result["row_count"],11)
            self.assertEqual(len(result["accepted"]),2)
            self.assertEqual(result["accepted"][0]["mid"],42)
            self.assertEqual(result["accepted"][1]["mid"],-.75)
            self.assertEqual(result["reason_counts"],dict(ambiguous_duplicate_timestamp=2,
                crossed_market=1,future_timestamp=1,invalid_or_naive_timestamp=1,
                missing_bid_or_ask=1,stale_timestamp=1,superseded_timestamp=2))

    def test_bad_header_never_interprets_units(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"quotes.csv"
            file.write_text("maturity,mid\n2030-12-20,40\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"schema"):
                validate(file,to_utc("2026-12-07T12:00:00Z"),5)


if __name__=="__main__":
    unittest.main()
