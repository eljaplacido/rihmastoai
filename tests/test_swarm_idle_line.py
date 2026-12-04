"""The idle lane line (FR-SWV1-AC-9, CO-5): an idle coding session with open to-dos says so on its lane with a Nudge
prefilled with its first open to-do, the same words Ask Rihma says; nothing is sent until a person confirms."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, ViewCase, tree  # noqa: E402

from kernel import swarm_chat, swarm_idle, swarm_plus  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TODOS = [("Fix the login form", "in_progress"), ("Write the login tests", "pending"), ("Old step", "completed")]
LABEL = f"Claude Code {SID[:8]}"


class IdleLineTest(ViewCase):
    def setUp(self) -> None:
        super().setUp()
        self.session(self.main, SID, minutes_ago=120, todos=TODOS)

    def test_FR_SWV1_AC_9_an_idle_session_with_open_to_dos_gets_its_line_and_prefilled_nudge(self):
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual(len(v["idle"]), 1)
        line = v["idle"][0]
        self.assertEqual((line["key"], line["to"], line["session"], line["todos_open"]),
                         ("claude-code:1a2b3c4d", "claude-code", SID[:8], 2))
        self.assertEqual(line["said"], f'{LABEL} is idle with 2 to-do(s) open: say "nudge {LABEL}: ..." to wake it.')
        self.assertEqual(line["prefill"], "Carry on with Fix the login form, or say in the agent channel what blocks "
                                          "you.")

    def test_FR_SWV1_AC_9_the_lane_and_ask_rihma_say_the_same_words(self):
        line = swarm_plus.view(self.p, "24h")["idle"][0]
        said = swarm_chat.answer(self.factory, "what are my agents doing?", self.p, "developer")
        self.assertIn(line["said"], said["answer"])
        self.assertEqual(said["propose"], [])

    def test_FR_SWV1_AC_9_an_active_session_or_one_with_no_open_to_dos_has_none(self):
        self.session(self.main, SID, minutes_ago=1, todos=TODOS)
        self.assertEqual(swarm_plus.view(self.p, "24h")["idle"], [])
        self.session(self.main, SID, minutes_ago=120, todos=[("Done", "completed")])
        self.assertEqual(swarm_plus.view(self.p, "24h")["idle"], [])

    def test_FR_SWV1_AC_9_an_archived_project_has_no_idle_line(self):
        v = swarm_plus.view(self.p, "24h")
        archive(self.factory, self.p.pid, person=PERSON, persona="business_owner", reason="moved")
        p = self.factory.project(self.p.pid)
        self.assertEqual(swarm_idle.idle(p, v), [])

    def test_FR_SWV1_AC_9_reading_writes_nothing_and_the_lane_draws_it(self):
        before = tree(self.factory.home)
        swarm_plus.view(self.p, "24h")
        self.assertEqual(tree(self.factory.home), before)
        js = (ROOT / "cockpit" / "static" / "swarm_agents.js").read_text(encoding="utf-8")
        for needle in ("v.idle", "prefill", "sw-idle"):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
