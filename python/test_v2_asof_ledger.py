from copy import deepcopy
from pathlib import Path
import unittest

from v2_asof_ledger import audit, read_events, series, snapshot, to_utc

ROOT=Path(__file__).resolve().parents[1]
LEDGER=ROOT/"data/v2_asof_quotes_example.csv"
PLAN=ROOT/"data/v2_asof_plan_example.json"

def choose(row):
    return row["reference"]=="Aster" and row["source"]=="vendorA" and row["quote_type"]=="PAR_SPREAD_BP"

class PointInTimeTests(unittest.TestCase):
    def test_hand_checkpoint_no_future_correction(self):
        a=audit(LEDGER,PLAN)
        picked=[[(r["quote_id"],r["revision"],r["mid"]) for r in s["selected"] if choose(r)] for s in a["windows"]]
        self.assertEqual(picked,[[("A1",0,104.)],[("A1",1,121.)],[],[],[("A2",0,109.)],[("A2",0,109.)]])
        self.assertEqual(a["coverage_by_split"]["test"],{"total":4,"complete":1})
        self.assertIn("latest_cancelled",[x["reason"] for x in a["windows"][2]["missing"]])

    def test_future_mutation_does_not_change_history_even_if_malformed(self):
        rows=list(read_events(LEDGER))
        t=to_utc("2026-12-07T10:00:00Z")
        prefix=[e for e in rows if e[0]<=t]
        req={series(r) for _,r in prefix if choose(r)}
        want=snapshot(prefix,t,1,req)
        self.assertEqual(snapshot(list(reversed(rows)),t,1,req),want)
        self.assertEqual(snapshot(prefix+[(to_utc("2026-12-07T10:00:01Z"),{})],t,1,req),want)

    def test_contemporaneous_move_needs_real_availability(self):
        out=audit(LEDGER,PLAN)["windows"]
        for snap in out:
            for row in snap["selected"]:
                self.assertLessEqual(row["as_of"],row["available_at"])
                self.assertLessEqual(row["available_at"],snap["decision_utc"])
        self.assertFalse(out[3]["complete_required"])
        self.assertFalse(out[4]["complete_required"])

    def test_bad_chain_and_invalid_latest_mark_fail_closed(self):
        rows=list(read_events(LEDGER))
        t=to_utc("2026-12-07T10:20:00Z")
        req={series(r) for _,r in rows if choose(r)}
        for field,value in (("revision","2"),("bid","999"),("as_of","2026-12-07T08:00:00Z")):
            bad=deepcopy(rows)
            for _,r in bad:
                if r["quote_id"]=="A1" and r["action"]=="CORRECT":
                    r[field]=value
            got=snapshot(bad,t,1,req)
            self.assertFalse(got["complete_required"])
            self.assertFalse(any(choose(r) for r in got["selected"]))

    def test_equal_observation_is_ambiguous_with_distinct_ids(self):
        rows=list(read_events(LEDGER))
        a,r=next((a,r) for a,r in rows if r["quote_id"]=="A1" and r["revision"]=="0")
        copy=dict(r,quote_id="other")
        t=to_utc("2026-12-07T10:00:00Z")
        got=snapshot(rows+[(a,copy)],t,1,{series(r)})
        self.assertIn("ambiguous_latest_observation",[x["reason"] for x in got["missing"]])
