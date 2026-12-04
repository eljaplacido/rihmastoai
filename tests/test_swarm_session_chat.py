"""Ask Rihma about one coding agent session (FR-SWM1-AC-19, kernel/swarm_session_chat.py): what an idle session last
did, its open to-dos, and a nudge to carry on proposed with prefilled words the person confirms or replaces.

The swarm's own fixtures (tests/test_swarm.py): one Claude Code session in the project's folder, idle for two hours,
with a to-do list, an edited file, a last Bash call and its title; invented folders and ids in a temporary folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SID2, SwarmCase  # noqa: E402

from kernel import assistant, swarm_chat, swarm_session_chat  # noqa: E402

TODOS = [("Fix the login form", "in_progress"), ("Write the login tests", "pending"), ("Old step", "completed"),
         ("Ship it", "pending")]


class IdleSessionCase(SwarmCase):
    def setUp(self) -> None:
        super().setUp()
        self.session(self.main, SID, minutes_ago=120, todos=TODOS, touched=[self.main / "app.py"])
        self.label = f"Claude Code {SID[:8]}"


class SessionQuestionTest(IdleSessionCase):
    def test_FR_SWM1_AC_19_a_named_session_says_what_it_last_did_and_a_nudge_to_carry_on_is_proposed(self):
        for q in (f"what is session {SID[:8]} doing?", "what did the claude session last do?",
                  f"what is {SID[:8]} session up to?"):
            said = swarm_chat.answer(self.factory, q, self.p, "developer")
            text = said["answer"]
            self.assertIn(f"{self.label} is not active: idle since", text, q)
            self.assertIn('last did Bash', text, q)
            self.assertIn('on "Add the loan form"', text, q)
            self.assertIn("3 to-dos open", text, q)
            [p] = said["propose"]
            args = p["args"]
            self.assertEqual((args["op"], args["to"], args["session"], args["kind"]),
                             ("nudge_agent", "claude-code", SID[:8], "instruct"), q)
            self.assertEqual(args["text"], "Carry on with Fix the login form, or say in the agent channel what blocks "
                                           "you.")
            self.assertIn("Confirm it below, signed", text)        # the proposal card has no field to edit in
            self.assertIn(f'to send other words, say "nudge {self.label}: <your words>"', text)
            self.assertNotIn("Edit the words", text)
            self.assertEqual(said["navigate"], {"route": f"#/p/{self.p.pid}/swarm", "control": "swarm_nudge"})
        none = swarm_chat.answer(self.factory, "what is session 0badf00d doing?", self.p, "developer")
        self.assertIn("No session 0badf00d worked on", none["answer"])
        self.assertEqual(none["propose"], [])

    def test_FR_SWM1_AC_19_which_sessions_are_idle_lists_each_with_what_it_last_did(self):
        self.session(self.main, SID2, minutes_ago=1)                 # active: not listed
        said = swarm_chat.answer(self.factory, "which sessions are idle?", self.p, "developer")
        self.assertIn(f"- {self.label}: idle since", said["answer"])
        self.assertNotIn(f"Claude Code {SID2[:8]}:", said["answer"])
        self.assertEqual([(p["args"]["op"], p["args"]["session"]) for p in said["propose"]],
                         [("nudge_agent", SID[:8])])

    def test_FR_SWM1_AC_19_the_swarm_answer_says_what_an_idle_lane_last_did_and_how_to_wake_it_proposing_nothing(self):
        for q in ("what are my agents doing?", "who is working on this?"):
            said = swarm_chat.answer(self.factory, q, self.p, "developer")
            self.assertIn(f"- {self.label}: idle since", said["answer"], q)
            self.assertNotIn("last active", said["answer"])
            self.assertIn(f'say "nudge {self.label}: ..." to wake it', said["answer"], q)
            self.assertEqual(said["propose"], [], q)                 # a reading question proposes no write (AC-17)
        # the words it tells the person to say reach the nudge, to that session, through Ask Rihma
        got = assistant.ask(self.factory, f"nudge {self.label}: carry on with the login tests", persona="developer",
                            project_id=self.p.pid)
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["session"], args["text"]),
                         ("nudge_agent", SID[:8], "carry on with the login tests"))

    def test_FR_SWM1_AC_19_last_did_falls_back_to_the_files_and_prompt_and_says_when_nothing_is_recorded(self):
        lane = {"active": False, "last_active_at": "2026-12-02T14:02:00Z", "now_doing": None, "title": None,
                "todos_open": 0}
        self.assertEqual(swarm_session_chat.last_did(lane, {"files_touched": ["src/cart.ts"],
                                                            "last_prompt": "Tidy the cart"}, "2026-12-02T15:00:00Z"),
                         'idle since 14:02; last touched src/cart.ts on "Tidy the cart"')
        self.assertEqual(swarm_session_chat.last_did(lane, {"last_prompt": "Tidy the cart"}, "2026-12-03T09:00:00Z"),
                         'idle since 2026-12-02 14:02; last asked "Tidy the cart"')
        self.assertEqual(swarm_session_chat.last_did(lane, {}, "2026-12-02T15:00:00Z"),
                         "idle since 14:02; what it last did is not recorded")


if __name__ == "__main__":
    import unittest

    unittest.main()
