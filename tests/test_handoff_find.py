"""FR-HOF1: a hand-off's tracker where the hand-off is: the task's panel reads the hand-offs of that task, the channel's
hand-off message reads its own, both as the Board shows them (kernel/handoff_state.py), through the cockpit's read
route, and Ask Rihma says where a named task's hand-off stands, step by step, by rule."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from delivery_fixture import CONTRACT, DANA  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import handoff_chat, handoff_find, handoff_state, task_detail  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class HandoffFindTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Cart", mode="mixed", maturity="demo")
        self.p.write("contract.json", CONTRACT)
        self.p.write("tasks.json", {"T-001": {"status": "pending"}, "T-002": {"status": "pending"}})

    def handed(self, tid="T-002") -> dict:
        return task_detail.handoff(self.p, tid, to="claude-code", **DANA)

    def test_FR_HOF1_AC_1_the_task_reads_its_own_hand_offs_as_the_board_shows_them(self):
        self.assertEqual(handoff_find.of_task(self.p, "T-002"), [])
        got = self.handed()
        rows = handoff_find.of_task(self.p, "T-002")
        self.assertEqual([r["handoff"] for r in rows], [got["message"]["id"]])
        board = next(s for s in handoff_state.states(self.p) if s["handoff"] == got["message"]["id"])
        self.assertEqual(rows[0], board)                                   # the same state as the Board's
        self.assertEqual(handoff_find.of_task(self.p, "T-001"), [])
        self.assertEqual(handoff_find.of_task(self.p, "../T-002"), [])     # a malformed id reads nothing

    def test_FR_HOF1_AC_2_the_channel_message_reads_the_hand_off_it_gave(self):
        got = self.handed()
        mid = got["message"]["id"]
        self.assertEqual([r["handoff"] for r in handoff_find.of_message(self.p, mid)], [mid])
        other = ch.post(self.p, author=ch.person("Dana Example", "developer"), kind="note", text="hello")
        self.assertEqual(handoff_find.of_message(self.p, other["id"]), [])

    def test_FR_HOF1_AC_3_the_read_route_serves_both_and_records_nothing(self):
        got = self.handed()
        before = len(self.p.ledger().records())
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/handoffs?task=T-002")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["handoffs"][0]["handoff"], got["message"]["id"])
        self.assertIn("steps", out["handoffs"][0])
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/handoffs?message={got['message']['id']}")
        self.assertEqual((status, len(out["handoffs"])), (200, 1))
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/handoffs")   # neither named: all, as the Board
        self.assertEqual((status, [x["handoff"] for x in out["handoffs"]]), (200, [got["message"]["id"]]))
        self.assertEqual(len(self.p.ledger().records()), before)

    def test_FR_HOF1_AC_4_ask_rihma_says_where_a_named_tasks_hand_off_stands_by_rule(self):
        none = handoff_chat.status_answer(self.p, "did the hand-off of T-001 work?")
        self.assertIn("Nothing of T-001 was handed", none["answer"])
        got = self.handed()
        out = handoff_chat.status_answer(self.p, "where does T-002's hand-off stand?")
        self.assertEqual(out["by"], "rule")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/tasks/T-002", "control": "handoff_tracker"})
        self.assertIn(got["message"]["id"], json.dumps(handoff_find.of_task(self.p, "T-002")))
        self.assertIn("Take me there opens T-002", out["answer"])
        self.assertIsNone(handoff_chat.status_answer(self.p, "hand off T-002 to Claude Code"))
        self.assertIsNone(handoff_chat.status_answer(self.p, "did my hand-off work?"))   # no task named
        whole = ask(self.factory, "did the hand-off of T-002 work?", project_id=self.p.pid, persona="developer")
        self.assertIn("Take me there opens T-002", whole["answer"])


if __name__ == "__main__":
    unittest.main()
