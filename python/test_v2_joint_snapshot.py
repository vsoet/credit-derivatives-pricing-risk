from datetime import date
import json
from pathlib import Path
import unittest

from v2_joint_snapshot import audit, curve_for, prepare, to_utc

ROOT=Path(__file__).resolve().parents[1]/"data"
LEDGER=ROOT/"v2_asof_quotes_example.csv"
PLAN=ROOT/"v2_asof_plan_example.json"
CURVES=ROOT/"v2_asof_discount_example.json"
T=[date(2031,12,23)]

class JointSnapshotTests(unittest.TestCase):
    def test_hand_pairs_and_contract_horizon(self):
        a=audit(LEDGER,PLAN,CURVES)
        self.assertEqual([w["paired_inputs_ready"] for w in a["windows"]],
                         [True,False,False,False,False,True])
        self.assertEqual([w["curve"]["status"] for w in a["windows"]],
           ["ready","curve_does_not_cover_required_dates","curve_does_not_cover_required_dates",
            "stale_curve","unsupported_curve_metadata","ready"])

    def test_future_curve_does_not_change_prior_selection(self):
        rows=list(prepare(json.loads(CURVES.read_text())["curves"]))
        t=to_utc("2026-12-07T10:00:00Z")
        a=curve_for(rows,t,"ratesA",.75,T)
        self.assertEqual(a,curve_for([(s,r) for s,r in rows if s<=t],t,"ratesA",.75,T))
        self.assertEqual(a["curve_id"],"term0")

    def test_no_extrapolation_and_log_discount_interpolation(self):
        rows=list(prepare(json.loads(CURVES.read_text())["curves"][:1]))
        t=to_utc("2026-12-07T10:00:00Z")
        target=date(2030,12,7)
        got=curve_for(rows,t,"ratesA",.75,[date(2028,12,7),target])
        w=(target-date(2028,12,7)).days/(date(2032,12,31)-date(2028,12,7)).days
        self.assertEqual(got["discount_factors"]["2028-12-07"],.96)
        self.assertAlmostEqual(got["discount_factors"][str(target)],.96**(1-w)*.8**w,14)
        self.assertEqual(curve_for(rows,t,"ratesA",.75,[date(2033,1,1)])["status"],
                         "curve_does_not_cover_required_dates")

    def test_bad_latest_curve_refuses_older_fallback_and_ambiguity(self):
        rows=list(prepare(json.loads(CURVES.read_text())["curves"][:1]))
        t=to_utc("2026-12-07T10:00:00Z")
        s,r=rows[0]
        self.assertEqual(curve_for(rows+[(s,dict(r))],t,"ratesA",.75,T)["status"],
                         "ambiguous_curve_observation")
        bad=dict(r,observed_at="2026-12-07T09:51:00Z",curve_id="broken",pillars=[])
        self.assertEqual(curve_for(rows+[(s,bad)],t,"ratesA",.75,T)["status"],"invalid_curve_pillars")
