"""The run timeline's next planned runs (FR-AUM1-AC-13): the window runs a day past now; each active scheduled
automation and each scheduled check says its next run (a check's last run plus its schedule, now when due); a paused
automation and a check run by hand have none; one past the window is said in the lane's tail; a project's lane
takes its soonest; a schedule set today misses nothing from before; Ask Rihma's "what runs next?" lists them."""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from console_fakes import PERSON  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import automation_chat as chat  # noqa: E402
from kernel import automation_runs  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel import automations_run as arun  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

WATCH = {"kind": "watch", "what": "commits"}
PASSED = {"verdict": "passed", "summary": "no secret found in 3 files", "evidence": []}


class NextRunTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Loans")          # the clock: Sunday 2026-11-22 12:00 UTC

    def _add(self, name: str, trigger: dict) -> dict:
        return au.add(self.factory, {"name": name, "trigger": trigger, "action": WATCH,
                                     "scope": {"kind": "project", "projects": [self.p.pid]}},
                      person=PERSON, persona="developer")

    def _lanes(self) -> dict:
        arun.tick(self.factory, arun.Tools())
        r = automation_runs.runs(self.factory, self.p)
        self.assertEqual((r["now"], r["until"]), ("2026-11-22T12:00:00Z", "2026-11-23T12:00:00Z"))
        return {lane["item"]: lane for lane in r["lanes"]}

    def test_FR_AUM1_AC_13_each_scheduled_lane_says_its_next_run_and_a_paused_one_none(self):
        daily = self._add("Daily look", {"kind": "schedule", "daily": "07:00"})
        weekly = self._add("Weekly look", {"kind": "schedule", "weekly": "wed 07:00"})
        paused = self._add("Paused look", {"kind": "schedule", "daily": "09:00"})
        au.pause(self.factory, paused["id"], person=PERSON, persona="developer")
        lanes = self._lanes()
        self.assertEqual(lanes[daily["id"]]["next_at"], "2026-11-23T07:00:00Z")
        self.assertEqual(lanes[daily["id"]]["tail"], "Every day at 07:00 UTC: 0 runs")    # nothing missed before
        self.assertEqual(lanes[weekly["id"]]["next_at"], "2026-11-25T07:00:00Z")
        self.assertTrue(lanes[weekly["id"]]["tail"].endswith("; next Wed 07:00 UTC"))   # past the window
        self.assertIsNone(lanes[paused["id"]]["next_at"])
        soon = automation_runs.upcoming(list(lanes.values()), self.factory.clock.now())
        self.assertEqual([(n["lane"], n["said"]) for n in soon[:2]],
                         [(f"{daily['id']}@{self.p.pid}", "in 19 h"), (f"{weekly['id']}@{self.p.pid}",
                                                                      "Wed 07:00 UTC")])
        factory = automation_runs.runs(self.factory, None)
        lane = next(lane for lane in factory["lanes"] if lane["project"] == self.p.pid)
        self.assertEqual(lane["next_at"], "2026-11-23T07:00:00Z")          # a project's soonest

    def test_FR_AUM1_AC_13_a_scheduled_check_runs_next_after_its_schedule_and_one_by_hand_never(self):
        cstore.enable(self.p, "secrets", person=PERSON, persona="developer", every="1d")
        cstore.record(self.p, "secrets", cstore.enabled(self.p)["secrets"], dict(PASSED), person=PERSON,
                      persona="developer", via="schedule")
        cstore.enable(self.p, "dependencies", person=PERSON, persona="developer")
        lanes = self._lanes()
        self.assertEqual(lanes["secrets"]["next_at"], "2026-11-23T12:00:00Z")
        self.assertIsNone(lanes["dependencies"]["next_at"])
        self.factory.clock.advance(days=2)                                 # overdue: due now
        r = automation_runs.runs(self.factory, self.p)
        lane = next(lane for lane in r["lanes"] if lane["item"] == "secrets")
        self.assertEqual(lane["next_at"], r["now"])

    def test_FR_AUM1_AC_13_ask_rihma_says_what_runs_next(self):
        none = ask(self.factory, "what runs next?", persona="developer", project_id=self.p.pid)
        self.assertEqual(none["by"], "rule")
        self.assertIn("Nothing is planned to run", none["answer"])
        daily = self._add("Daily look", {"kind": "schedule", "daily": "07:00"})
        arun.tick(self.factory, arun.Tools())
        out = ask(self.factory, "what runs next?", persona="developer", project_id=self.p.pid)
        self.assertIn(f"Next planned: {daily['id']} Daily look in 19 h (2026-11-23T07:00:00Z)", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/automations", "control": "automations_open"})
        named = chat.next_answer(self.factory, self.p, f"when does {daily['id']} run next?")
        self.assertIn(daily["id"], named["answer"])
        self.assertTrue(chat.NEXT.search("what is scheduled?"))
        ran = chat.runs_answer(self.factory, self.p, "did the automations miss a run?")
        self.assertIn(f"Next planned: {daily['id']} Daily look in 19 h", ran["answer"])


if __name__ == "__main__":
    unittest.main()
