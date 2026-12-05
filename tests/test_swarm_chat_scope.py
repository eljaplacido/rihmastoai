"""Ask Rihma's swarm answers keep to questions about the coding agents (FR-SWM1-AC-18, FR-SWM1-AC-19): a stuck card, a
blocked release, pausing the project, a release or how to start a session keep the answers they had before the swarm
learned them, through the whole chain.

The swarm's own fixtures (tests/test_swarm.py): one Claude Code session in the project's folder; invented folders and
session ids in a temporary folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SwarmCase  # noqa: E402

from kernel import assistant, nudge, swarm, swarm_chat  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

SWARM = ["the agent swarm"]


class ScopeCase(SwarmCase):
    def ask(self, q: str) -> dict:
        return assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)


class StuckScopeTest(ScopeCase):
    def test_FR_SWM1_AC_18_a_card_or_release_that_is_blocked_keeps_the_boards_blocked_answer(self):
        from kernel.ask_records_read import blocking

        self.session(self.main, SID)
        # the Board's own answer, with its first step's own place (FR-NXT1): never the swarm's
        board = blocking(self.factory, self.p, "developer", "why is this card blocked?")
        for q in ("why is this card blocked?", "why is this card stuck?", "why is the release blocked?",
                  "why are the tests blocked?", "what is the gate stuck on?"):
            got = self.ask(q)
            self.assertNotEqual(got["sources"], SWARM, (q, got["answer"]))
            self.assertIn("Nothing blocks Shop", got["answer"], q)
            self.assertEqual(got["navigate"], board["navigate"], q)
        deploy = self.ask("why did the deploy stop?")
        self.assertNotEqual(deploy["sources"], SWARM, deploy["answer"])
        self.assertTrue(deploy["navigate"]["route"].endswith("/destinations"), deploy["navigate"])

    def test_FR_SWM1_AC_18_a_lane_that_is_not_stuck_is_named_as_the_swarm_shows_it(self):
        self.session(self.main, SID)
        for q, who in (("why is cursor stuck?", "Cursor"), ("why is claude code stuck?", "Claude Code"),
                       (f"why is session {SID[:8]} stuck?", f"Claude Code {SID[:8]}"),
                       ("why are my agents stuck?", "Nothing")):
            got = self.ask(q)
            self.assertEqual(got["sources"], SWARM, (q, got["answer"]))
            self.assertTrue(got["answer"].startswith(f"{who} is not stuck on Shop" if who != "Nothing" else
                                                     "Nothing is stuck on Shop"), (q, got["answer"]))

    def test_FR_SWM1_AC_18_the_stuck_cards_question_with_its_lane_key_is_still_the_swarms_answer(self):
        self.session(self.main, SID)
        nudge.create(self.p, to="claude-code", text="What is left?", person="Aino", persona="developer",
                     session=SID[:8])
        self.clock.advance(minutes=30)                         # not delivered: nothing in its folder hears a nudge
        [stuck] = swarm.view(self.p, "24h")["stuck"]
        for lane in (stuck["lane"], "au:nightly"):            # as cockpit/static/swarm.js asks: "Why is " + x.lane
            got = self.ask(f"Why is {lane} stuck on this project, and what do I do?")
            self.assertEqual(got["sources"], SWARM, (lane, got["answer"]))
        got = self.ask(f"Why is {stuck['lane']} stuck on this project, and what do I do?")
        self.assertIn("Stuck now:", got["answer"])
        self.assertEqual([p["args"]["op"] for p in got["propose"]], ["apply_fixes"])
        other = self.ask("Why is au:nightly stuck on this project, and what do I do?")
        self.assertTrue(other["answer"].startswith("Au:nightly is not stuck on Shop"), other["answer"])


class LaneOpScopeTest(ScopeCase):
    def test_FR_SWM1_AC_18_pause_the_agent_still_proposes_the_projects_pause(self):
        self.session(self.main, SID)
        got = self.ask("pause the agent")
        self.assertNotEqual(got["sources"], SWARM, got["answer"])
        self.assertEqual(got["navigate"]["control"], "pause")
        self.assertNotIn("nudge_agent", [p["args"].get("op") for p in got["propose"]])

    def test_FR_SWM1_AC_18_release_restart_and_stop_questions_are_not_session_operations(self):
        self.session(self.main, SID)
        rel = self.ask("release the new version to the agent")
        self.assertTrue(rel["navigate"]["route"].endswith("/releases"), rel["navigate"])
        for q in ("release the new version to the agent", "stop claude code from editing main",
                  "freeze the agent rules", "how do I hold the session token?", "restart the cursor agent"):
            got = self.ask(q)
            self.assertNotEqual(got["sources"], SWARM, (q, got["answer"]))
            self.assertNotIn("nudge_agent", [p["args"].get("op") for p in got["propose"]], q)
            self.assertNotEqual((got.get("navigate") or {}).get("control"), "swarm_nudge", (q, got["answer"]))

    def test_FR_SWM1_AC_18_on_an_archived_project_those_questions_are_not_refused_as_swarm_writes(self):
        self.session(self.main, SID)
        archive(self.factory, self.p.pid, person="Aino", persona="business_owner", reason="a copy")
        for q in ("pause the agent", "release the new version to the agent", "stop claude code from editing main"):
            self.assertIsNone(swarm_chat.answer(self.factory, q, self.factory.project(self.p.pid), "developer"), q)


class SessionScopeTest(ScopeCase):
    def test_FR_SWM1_AC_19_how_to_start_a_session_keeps_the_next_steps_answer(self):
        self.session(self.main, SID)
        got = self.ask("how do I start a claude session?")
        self.assertNotEqual(got["sources"], SWARM, got["answer"])
        self.assertNotIn("nudge_agent", [p["args"].get("op") for p in got["propose"]])

    def test_FR_SWM1_AC_19_is_a_session_connected_is_the_swarm_overview_not_a_missing_session(self):
        self.session(self.main, SID)
        got = self.ask("is the cursor session connected?")
        self.assertNotIn("No session", got["answer"])
        self.assertNotIn("cursor session worked on", got["answer"])

    def test_FR_SWM1_AC_19_a_tool_with_no_session_is_named_by_its_label(self):
        self.session(self.main, SID)
        got = swarm_chat.answer(self.factory, "what is the cursor session doing?", self.p, "developer")
        self.assertIn("No Cursor session worked on Shop in the last 7 days.", got["answer"])
        self.assertEqual(got["propose"], [])


class SwarmViewNonStealingTest(ScopeCase):
    def test_FR_SWV1_AC_6_unrelated_questions_are_not_stolen_by_swarm_view_chat(self):
        self.session(self.main, SID)
        for q in (
            "what does Rihma know about this project?",
            "which rules does Cursor have?",
            "which rules does this project have?",
            "which rules are on?",
            "which rules are active for approvals?",
            "how much has this project used?",
            "how much has agentops used?",
            "when did my laptop last check in?",
        ):
            got = self.ask(q)
            self.assertNotEqual(got["sources"], SWARM, (q, got["answer"]))
            self.assertNotIn((got.get("navigate") or {}).get("control"),
                             ("swarm_known", "swarm_rule", "swarm_usage", "swarm_nudge"), (q, got["answer"]))

    def test_FR_SWV1_AC_6_swarm_session_questions_still_route_to_the_swarm(self):
        self.session(self.main, SID)
        for q, ctrl in (
            (f"what does the Claude Code session {SID[:8]} know?", "swarm_known"),
            (f"which rules did session {SID[:8]} load?", "swarm_known"),
            ("which rules did it load?", "swarm_known"),
            ("which swarm rules are on?", "swarm_rule"),
            ("which attention rules are active?", "swarm_rule"),
            ("how much has the claude session used?", "swarm_usage"),
            ("when did Claude Code last check in?", "swarm_nudge"),
        ):
            got = self.ask(q)
            self.assertEqual(got["sources"], SWARM, (q, got["answer"]))
            self.assertEqual((got.get("navigate") or {}).get("control"), ctrl, (q, got["answer"]))


if __name__ == "__main__":
    import unittest

    unittest.main()
