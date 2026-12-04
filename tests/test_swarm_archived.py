"""The swarm on an archived project (FR-SWM1-AC-20, kernel/swarm_chat.py ``archived``): every swarm answer says the
project is archived first, Take me there opens Projects, Archived (Restore), and nothing is proposed (AC-17 holds).

The swarm's own fixtures (tests/test_swarm.py): invented folders and session ids in a temporary folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SwarmCase  # noqa: E402

from kernel import archived_state, nudge, swarm_chat  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

READS = ("show me the swarm", "who is working on this?", "did claude get my question?",
         f"what is session {SID[:8]} doing?", "why is claude code stuck?")
WRITES = ("connect my agents", "nudge claude code: run the tests", "withdraw my nudge", "pause the claude session")


class ArchivedSwarmTest(SwarmCase):
    def test_FR_SWM1_AC_20_every_swarm_answer_on_an_archived_project_points_at_restore_and_proposes_nothing(self):
        self.session(self.main, SID, minutes_ago=120, todos=[("Fix the login form", "pending")])
        nudge.create(self.p, to="claude-code", text="What is left?", person="Aino", persona="developer")
        archive(self.factory, self.p.pid, person="Aino", persona="business_owner", reason="moved elsewhere")
        p = self.factory.project(self.p.pid)
        st = archived_state.state(p)
        for q in READS + WRITES:
            said = swarm_chat.answer(self.factory, q, p, "developer")
            self.assertIsNotNone(said, q)
            self.assertTrue(said["answer"].startswith(st["line"]), (q, said["answer"]))
            self.assertEqual(said["navigate"], {"route": "#/projects", "control": "restore_project"}, q)
            self.assertIn('say "restore it" or press Restore', said["answer"], q)
            self.assertEqual(said["propose"], [], q)
            self.assertIn("restore_project", said["matches"], q)
        reading = swarm_chat.answer(self.factory, "did claude get my question?", p, "developer")["answer"]
        self.assertIn("N-0001", reading)                                         # a read keeps its reading
        self.assertIn("restore it first", swarm_chat.answer(self.factory, "connect my agents", p, "developer")["answer"])

    def test_FR_SWM1_AC_20_a_live_project_is_answered_as_before(self):
        self.session(self.main, SID)
        said = swarm_chat.answer(self.factory, "nudge claude code: run the tests", self.p, "developer")
        self.assertEqual(said["propose"][0]["args"]["op"], "nudge_agent")
        self.assertEqual(said["navigate"], {"route": f"#/p/{self.p.pid}/swarm", "control": "swarm_nudge"})


if __name__ == "__main__":
    import unittest

    unittest.main()
