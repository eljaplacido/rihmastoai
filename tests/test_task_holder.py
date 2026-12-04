"""FR-LND1-AC-10: the Tasks view, a task's panel, the Swarm and the Console say who holds each task now (a person, a
coding agent session, a hand-off waiting, Rihma's builder), since when, why, with its Swarm lane; the newest act wins;
an ended session or stalled hand-off is said stale; a done task has none; Ask Rihma answers it by rule."""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from delivery_fixture import DANA, SID, SID2, DeliveryCase  # noqa: E402

from kernel import devsessions, handoff_live, task_detail, task_holder, task_holder_chat  # noqa: E402
from kernel.store import FixedClock  # noqa: E402


class TaskHolderTest(DeliveryCase):
    def later(self, minutes: int) -> None:
        self.now = self.now + dt.timedelta(minutes=minutes)
        self.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock

    def held(self) -> dict:
        from kernel import agent_sessions

        agent_sessions.clear_cache()
        return task_holder.holders(self.p)

    def test_FR_LND1_AC_10_nobody_holds_a_new_task_and_a_person_who_starts_it_does(self):
        self.assertEqual(self.held(), {"T-001": None, "T-002": None, "T-003": None})
        task_detail.start(self.p, "T-001", **DANA)
        h = self.held()["T-001"]
        self.assertEqual((h["kind"], h["label"], h["lane"], h["href"]), ("person", "Dana Example", None, None))
        self.assertIn("started by a person", h["why"])
        task_detail.mark_done(self.p, "T-001", evidence="the suite passed", **DANA)
        self.assertIsNone(self.held()["T-001"])                                   # done: nobody holds it

    def test_FR_LND1_AC_10_a_session_naming_the_task_holds_it_with_its_swarm_lane(self):
        self.session(self.main, SID, title="Work on T-002: the tax")
        h = self.held()["T-002"]
        self.assertEqual((h["kind"], h["lane"]), ("agent", "claude-code:" + SID[:8]))
        self.assertEqual(h["href"], f"#/p/{self.p.pid}/swarm/claude-code:{SID[:8]}")
        self.assertFalse(h["stale"])
        self.assertEqual(task_holder.by_lane(self.p), {"claude-code:" + SID[:8]: ["T-002"]})
        self.session(self.main, SID2, minutes_ago=600, started_hours_ago=12, todos=[("Finish T-003", "pending")])
        old = self.held()["T-003"]
        self.assertTrue(old["stale"])                                              # its session is not active
        self.assertIn("not active now", old["why"])

    def test_FR_LND1_AC_10_a_recorded_session_holds_its_tasks_until_it_ends_then_it_is_stale(self):
        devsessions.record(self.p, harness="claude-code", event="start", session="abcdef12-0000", tasks=["T-003"],
                           **DANA)
        h = self.held()["T-003"]
        self.assertEqual((h["kind"], h["lane"], h["stale"]), ("agent", "claude-code:abcdef12", False))
        self.later(5)
        devsessions.record(self.p, harness="claude-code", event="end", session="abcdef12-0000", tasks=["T-003"],
                           **DANA)
        self.assertTrue(self.held()["T-003"]["stale"])
        self.assertIn("has ended", self.held()["T-003"]["why"])

    def test_FR_LND1_AC_10_a_hand_off_waiting_holds_its_task_and_the_newest_act_wins(self):
        self.session(self.main, SID, title="the cart page")
        self.connect(SID)
        task_detail.start(self.p, "T-002", **DANA)
        self.assertEqual(self.held()["T-002"]["kind"], "person")
        self.later(3)
        handoff_live.deliver(self.p, to="claude-code", session=SID, change="T-002", **DANA)
        h = self.held()["T-002"]
        self.assertEqual((h["kind"], h["to"], h["lane"]), ("agent", "claude-code", "claude-code:" + SID[:8]))
        self.assertIn("hand-off", h["label"])
        self.assertEqual(task_detail.detail(self.p, "T-002")["holder"]["lane"], "claude-code:" + SID[:8])
        rows = {r["id"]: r for r in task_detail.rows(self.p)["tasks"]}
        self.assertEqual(rows["T-002"]["holder"]["kind"], "agent")
        self.assertIsNone(rows["T-001"]["holder"])

    def test_FR_LND1_AC_10_the_builder_holds_what_it_builds(self):
        self.p.write("tasks.json", {"T-001": {"status": "building", "rounds": [{"at": "2026-12-01T10:00:00Z"}]}})
        h = self.held()["T-001"]
        self.assertEqual((h["kind"], h["lane"], h["since"]), ("rihma", "rihma:builder", "2026-12-01T10:00:00Z"))

    def test_FR_LND1_AC_10_ask_rihma_says_who_holds_a_task_and_proposes_the_next_step(self):
        got = task_holder_chat.answer(self.factory, "who holds T-001?", self.p, "developer")
        self.assertIn("Nobody holds T-001", got["answer"])
        self.assertEqual(got["by"], "rule")
        self.assertEqual(got["propose"][0]["args"]["op"], "start_task")
        self.session(self.main, SID2, minutes_ago=600, started_hours_ago=12, title="T-003 shipping")
        self.held()                                                               # the sessions read afresh
        stalled = task_holder_chat.answer(self.factory, "who is working on T-003?", self.p, "developer")
        self.assertIn("looks stalled", stalled["answer"])
        self.assertEqual(stalled["propose"][0]["args"]["op"], "nudge_agent")
        self.assertEqual(stalled["navigate"]["route"], f"#/p/{self.p.pid}/tasks/T-003")
        self.session(self.main, SID, title="T-002 tax")
        self.held()
        work = task_holder_chat.answer(self.factory, "what is Claude Code working on here?", self.p, "developer")
        self.assertIn("T-002", work["answer"])
        self.assertEqual(work["navigate"]["route"], f"#/p/{self.p.pid}/swarm/claude-code:{SID[:8]}")
        missing = task_holder_chat.answer(self.factory, "who holds T-099?", self.p, "developer")
        self.assertIn("has no task T-099", missing["answer"])
        self.assertIsNone(task_holder_chat.answer(self.factory, "who holds T-001?", None, "developer"))
        # generic swarm status question must not be stolen from swarm_chat
        self.assertIsNone(task_holder_chat.answer(self.factory, "What are my agents doing on this project?", self.p,
                                                  "developer"))
        from kernel import assistant

        swarm_ans = assistant.ask(self.factory, "What are my agents doing on this project?", project_id=self.p.pid,
                                  persona="developer")
        self.assertNotIn("task_holder", swarm_ans.get("matches") or [])
        held_q = task_holder_chat.answer(self.factory, "which tasks are my agents holding?", self.p, "developer")
        self.assertIsNotNone(held_q)
        self.assertIn("T-002", held_q["answer"])


if __name__ == "__main__":
    unittest.main()
