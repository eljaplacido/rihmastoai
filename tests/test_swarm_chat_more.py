"""Ask Rihma on the swarm, the rest of it (FR-SWM1-AC-18, kernel/swarm_chat_more.py): the stuck card's own question
answered through the whole chain with the item's fix, Connect all across projects, and hold or re-run a session.

The factory and the coding agent's home are the swarm's own fixtures (tests/test_swarm.py, tests/swarm_fixture.py):
invented folders and session ids in a temporary folder.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SwarmCase  # noqa: E402

from kernel import assistant, assistant_ops, nudge, swarm_chat, swarm_chat_more  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

STUCK_CARD = "Why is Claude Code stuck on this project, and what do I do?"     # cockpit/static/swarm.js, the Ask button


def _ops(said: dict) -> list:
    return [p["args"]["op"] for p in said["propose"]]


class StuckTest(SwarmCase):
    def stall(self) -> None:
        self.session(self.main, SID)
        nudge.create(self.p, to="claude-code", text="What is left?", person="Aino", persona="developer")
        self.clock.advance(minutes=30)                         # not delivered: nothing in its folder hears a nudge

    def test_FR_SWM1_AC_18_the_stuck_cards_question_is_the_swarms_answer_through_the_whole_chain(self):
        self.stall()
        for q in (STUCK_CARD, "Why is claude-code stuck on this project, and what do I do?",
                  "what is the agent stuck on?", "why did claude code stop?"):
            got = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)
            self.assertEqual(got["sources"], ["the agent swarm"], (q, got["answer"]))
            self.assertIn("Stuck now:", got["answer"], q)
            self.assertIn("a nudge was sent that it cannot hear yet", got["answer"], q)
            self.assertEqual(_ops(got), ["apply_fixes"], q)              # Connect it, the item's own fix
            self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/swarm", "control": "fixes_apply"}, q)

    def test_FR_SWM1_AC_18_nothing_stuck_says_so_and_names_the_oldest_open_nudge(self):
        self.session(self.main, SID)
        nudge.create(self.p, to="claude-code", text="Run the suite", person="Aino", persona="developer")
        said = swarm_chat.answer(self.factory, "why is nothing happening?", self.p, "developer")
        self.assertIn("Nothing is stuck", said["answer"])
        self.assertIn("The oldest open nudge is N-0001 (", said["answer"])
        self.assertEqual(said["propose"], [])
        named = swarm_chat.answer(self.factory, "why is cursor stuck?", self.p, "developer")
        self.assertIn("Cursor is not stuck", named["answer"])            # as the Swarm labels the lane


class ConnectAllTest(SwarmCase):
    def other(self, title: str, name: str, sid: str):
        folder = self.work / name
        folder.mkdir()
        p = self.new(title=title)
        p.update_meta(source_kind="adopted", upstream=str(folder))
        p.write("adopted.json", {"source": str(folder), "source_kind": "path"})
        self.session(folder, sid + SID[8:])
        return p

    def test_FR_SWM1_AC_18_connect_all_proposes_one_fix_across_projects_and_leaves_archived_ones_out(self):
        self.session(self.main, SID)
        library = self.other("Library", "library", "abababab")
        gone = self.other("Old shop", "oldshop", "cdcdcdcd")
        archive(self.factory, gone.pid, person="Aino", persona="business_owner", reason="a copy")
        for q, project in (("connect all my agents", self.p), ("connect agents on every project", None),
                           ("connect my agents", None)):
            said = swarm_chat.answer(self.factory, q, project, "developer")
            self.assertEqual(set(_ops(said)), {"apply_fixes"}, q)        # one per fix (Cursor's too, if installed)
            by_fix = {p["args"]["fixes"][0]: p["args"]["projects"] for p in said["propose"]}
            self.assertEqual(set(by_fix["swarm.connect-claude"]), {self.p.pid, library.pid}, q)   # one, both projects
            self.assertFalse(any(gone.pid in pids for pids in by_fix.values()), q)
            self.assertEqual(said["navigate"]["control"], "fixes_apply")
            self.assertIn("archived projects are left out", said["answer"])
        via = assistant.ask(self.factory, "connect all my agents", persona="developer")
        self.assertIn("apply_fixes", _ops(via), via["answer"])


class HoldAndRerunTest(SwarmCase):
    def test_FR_SWM1_AC_18_hold_falls_back_to_a_nudge_to_stop_for_a_session_that_cannot_be_paused(self):
        self.session(self.main, SID)
        for op in ("hold_session", "resume_session", "rerun_lane"):
            self.assertIn(op, assistant_ops.OPS)          # M-143 and M-144 registered them (FR-SWM2-AC-10, AC-11)
        said = assistant.ask(self.factory, "pause the claude code session", persona="developer",
                             project_id=self.p.pid)      # not connected: its folder has no hook that can stop it
        self.assertIn("cannot be paused from Rihmasto", said["answer"])
        args = said["propose"][0]["args"]
        self.assertEqual((args["op"], args["to"], args["session"], args["text"]),
                         ("nudge_agent", "claude-code", SID[:8], swarm_chat_more.INTERIM))
        again = assistant.ask(self.factory, "re-run the claude session", persona="developer", project_id=self.p.pid)
        self.assertEqual(again["propose"], [])
        self.assertIn("a coding session is not re-run", again["answer"])

    def test_FR_SWM1_AC_18_hold_resume_and_rerun_are_proposed_when_their_operations_exist(self):
        self.session(self.main, SID)
        lane_ops = {op: (op, "POST", "/api/projects/{pid}/swarm/" + op, ("lane",), ("lane",), "swarm_nudge")
                    for op in ("hold_session", "resume_session", "rerun_lane")}
        with mock.patch.dict(assistant_ops.OPS, lane_ops):
            for q, op in (("hold the claude code session", "hold_session"),
                          (f"resume session {SID[:8]}", "resume_session"), ("rerun the claude lane", "rerun_lane")):
                said = swarm_chat.answer(self.factory, q, self.p, "developer")
                self.assertEqual(_ops(said), [op], q)
                self.assertEqual(said["propose"][0]["args"]["lane"], f"claude-code:{SID[:8]}", q)


if __name__ == "__main__":
    import unittest

    unittest.main()
