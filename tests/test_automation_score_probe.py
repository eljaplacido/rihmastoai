"""The automations scorecard's production column (FR-AUM1-AC-11): it shows only when some project runs in production
(or has Health's probe check), reads not applicable on the others, is covered by a probe of production on a schedule
or after a release, and is offered as "probe production" where nothing probes it."""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import automation_score, automations, scorecard  # noqa: E402

PROBE = automation_score.PROBE
ROOT = {"person": "Aino", "persona": "operations"}


class ProbeColumnTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.live, self.quiet = self.new(title="Loans"), self.new(title="Rooms")

    def _released(self):
        self.live.log("promoted", {"release": 1, "environment": "production", "revision": "c" * 40})

    def test_FR_AUM1_AC_11_no_column_until_a_project_runs_in_production(self):
        self.assertNotIn(PROBE, [c.key for c in automation_score.columns(self.live)])
        self.assertNotIn(PROBE, automation_score.cells(self.quiet))
        cols = [c["key"] for c in scorecard.grid(self.factory, "automations")["columns"]]
        self.assertNotIn(PROBE, cols)

    def test_FR_AUM1_AC_11_production_is_a_column_offered_where_unprobed_and_not_applicable_elsewhere(self):
        self._released()
        self.assertIn(PROBE, [c.key for c in automation_score.columns(self.live)])
        self.assertNotIn(PROBE, [c.key for c in automation_score.columns(self.quiet)])
        here = automation_score.cells(self.live)[PROBE]
        self.assertIn(here.state, ("suggested", "gap"))
        there = automation_score.cells(self.quiet)[PROBE]
        self.assertEqual((there.state, there.why), ("na", "nothing of it runs in production yet"))
        grid = scorecard.grid(self.factory, "automations")
        self.assertIn(PROBE, [c["key"] for c in grid["columns"]])
        offered = [f for f in automation_score.provide(self.factory) if f.kind == "probe_production"]
        self.assertEqual(offered[0].projects, [self.live.pid])
        self.assertEqual(offered[0].cause, f"automation_gap:{PROBE}")

    def test_FR_AUM1_AC_11_a_scheduled_probe_of_production_covers_it(self):
        self._released()
        automations.add(self.factory, {"name": "Probe production", "trigger": {"kind": "schedule", "every": "5m"},
                                       "action": {"kind": "probe", "environment": "production"},
                                       "scope": {"kind": "project", "project": self.live.pid}}, **ROOT)
        cell = automation_score.cells(self.live)[PROBE]
        self.assertNotIn(cell.state, ("suggested", "gap", "na"), cell)
        self.assertTrue(automation_score._covers(PROBE, automations.automations(self.factory)[-1]))
        staging = {"trigger": {"kind": "schedule", "every": "5m"}, "action": {"kind": "probe", "environment": "test"}}
        self.assertFalse(automation_score._covers(PROBE, staging))

    def test_FR_AUM1_AC_11_which_projects_are_not_covered_names_production_probed(self):
        from kernel import automation_chat

        self._released()
        out = automation_chat.portfolio_answer(self.factory, "operations")
        self.assertIn("Production probed", out["answer"])

    def test_FR_AUM1_AC_11_health_s_probe_check_alone_adds_the_column_with_health_s_state(self):
        from kernel import health_causes
        from kernel.checks import store as cstore

        cstore.enable(self.quiet, "probe", person="Aino", persona="operations",
                      config={"url": "https://rooms.example/health"})
        cstore.record(self.quiet, "probe", cstore.enabled(self.quiet)["probe"],
                      {"verdict": "failed", "summary": "503 from https://rooms.example/health", "evidence": []},
                      person="Aino", persona="operations", via="schedule")
        self.assertIn(PROBE, [c.key for c in automation_score.columns(self.quiet)])
        row = next(r for r in health_causes.project_rows(self.quiet) if r["kind"] == "probe")
        cell = automation_score.cells(self.quiet)[PROBE]
        self.assertEqual(cell.state, row["state"])
        self.assertTrue(cell.why.startswith("Health"), cell.why)
        self.assertEqual(cell.evidence_href, scorecard.href(self.quiet.pid, "checks"))

    def test_FR_AUM1_AC_11_a_failing_probe_automation_reads_failing_with_its_last_run(self):
        from kernel import automations_run as arun
        from kernel.store import updating_json

        self._released()
        a = automations.add(self.factory, {"name": "Probe production", "trigger": {"kind": "schedule", "every": "5m"},
                                           "action": {"kind": "probe", "environment": "production"},
                                           "scope": {"kind": "project", "project": self.live.pid}}, **ROOT)
        with updating_json(arun._path(self.factory, arun.STATE), {}) as st:
            st[a["id"]] = {"last": {"outcome": "failed", "detail": "production did not answer in 10s",
                                    "at": self.factory.clock.stamp()}}
        cell = automation_score.cells(self.live)[PROBE]
        self.assertEqual(cell.state, "failing")
        self.assertIn(f"{a['id']} failed its last run: production did not answer in 10s", cell.why)


if __name__ == "__main__":
    unittest.main()
