"""The ledger's activity for its chart (FR-VIZ3-AC-2): records per day by kind, decisions per accountable person, the
chain's verdict on top; a record with no time counted apart, never put on a day. And the figures' data the visuals
read beside their tables (FR-VIZ3-AC-1): the routes answer for every project and for Rihmasto's own records."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import runviz_data  # noqa: E402


class ActivityTest(FactoryTestCase):
    def test_FR_VIZ3_AC_2_records_per_day_by_kind_and_decisions_per_person_with_the_chains_verdict(self):
        p = self.new(title="Loans")
        p.log("decision", {"card": "C-0001", "verdict": "accept", "person": "Aino Example", "persona": "product_owner"})
        self.clock.advance(days=1)
        p.log("decision", {"card": "C-0002", "verdict": "reject", "person": "Ilkka Example", "persona": "it"})
        p.log("gate", {"task": "T-001", "verdict": "passed"})
        got = runviz_data.activity(p)
        self.assertTrue(got["intact"])
        self.assertEqual(len(got["days"]), 2)
        self.assertEqual(sum(d["total"] for d in got["days"]), got["records"] - got["undated"])
        self.assertEqual(got["days"][-1]["kinds"]["decision"], 1)
        self.assertEqual([d["person"] for d in got["decisions"]], ["Aino Example", "Ilkka Example"])
        self.assertIn("decision", got["kinds"])
        self.assertLessEqual(len(got["kinds"]), runviz_data.TOP + 1)

    def test_FR_VIZ3_AC_2_malformed_timestamp_is_counted_as_undated_not_a_crash(self):
        p = self.new(title="Loans")
        led = p.ledger()
        with open(led.path, "a", encoding="utf-8") as fh:
            fh.write('{"seq": 999, "event": {"kind": "note", "at": "not-a-valid-date-at-all", "payload": {}}}\n')
        got = runviz_data.activity(p)
        self.assertEqual(got["undated"], 1)


class ActivityRouteTest(CockpitTestCase):
    def test_FR_VIZ3_AC_1_the_figures_data_is_served_for_a_project_and_for_rihmastos_own_records(self):
        p = self.new(title="Loans")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/activity")
        self.assertEqual((status, got["project"]), (200, p.pid))
        self.assertGreaterEqual(got["records"], 1)
        status, own, _ = self.call("GET", "/api/projects/_factory/activity")
        self.assertEqual(status, 200, own)
        self.assertIn("days", own)


if __name__ == "__main__":
    unittest.main()
