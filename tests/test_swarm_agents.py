"""One row per agent with its lane, state, task and heartbeat; hand-off arrows from People to the session that took it
(FR-SWV1-AC-2, M-133)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import SID, SID2, ViewCase, tree  # noqa: E402

from kernel import swarm_chat, swarm_plus  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class AgentsTest(ViewCase):
    def test_FR_SWV1_AC_2_a_taken_hand_off_is_an_arrow_from_people_to_the_session_that_took_it(self):
        self.handoff(3, change="T-012")
        self.session(self.main, SID, minutes_ago=1, started_hours_ago=2)     # started an hour after the copy
        v = swarm_plus.view(self.p, "24h")
        hand = next(t for t in v["tracker"] if t["kind"] == "handoff")
        self.assertEqual(hand["taker"]["lane"], "claude-code:1a2b3c4d")
        self.assertTrue(hand["taker"]["inferred"])
        arrows = [k for k in v["links"] if k.get("kind") == "handoff"]
        self.assertEqual(len(arrows), 1)
        self.assertEqual((arrows[0]["from"]["row"], arrows[0]["to"]["row"]), ("people", "claude-code:1a2b3c4d"))
        self.assertTrue(arrows[0]["open"])                       # unanswered: drawn dashed
        self.assertEqual(arrows[0]["item"], hand["id"])

    def test_FR_SWV1_AC_2_a_hand_off_nobody_took_draws_no_arrow(self):
        self.handoff(3, change="T-012")
        self.session(self.main, SID, minutes_ago=1, started_hours_ago=6)     # it was running before: not inferred
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual([k for k in v["links"] if k.get("kind") == "handoff"], [])
        self.assertIsNone(next(t for t in v["tracker"] if t["kind"] == "handoff")["taker"])

    def test_FR_SWV1_AC_2_each_coding_lane_carries_its_heartbeat_age_from_the_hook(self):
        self.session(self.main, SID, minutes_ago=1)
        self.presence(SID, 3)
        lane = next(r for r in swarm_plus.view(self.p, "24h")["lanes"] if r["key"] == "claude-code:1a2b3c4d")
        self.assertEqual(lane["heartbeat"]["said"], "heard 3 min ago")
        self.assertEqual(lane["heartbeat"]["age_s"], 180)

    def test_FR_SWV1_AC_2_a_session_with_no_hook_says_no_heartbeat(self):
        self.session(self.main, SID2, minutes_ago=1)
        lane = next(r for r in swarm_plus.view(self.p, "24h")["lanes"] if r["key"] == "claude-code:5e6f7a8b")
        self.assertEqual(lane["heartbeat"], {"heard_at": None, "age_s": None, "said": "no hook heard: not connected"})
        status = swarm_chat.answer(self.factory, "what are my agents doing?", self.p, "developer")
        self.assertIn("no heartbeat: not connected", status["answer"])

    def test_FR_SWV1_AC_2_ask_rihma_names_who_took_the_hand_off_and_when_it_was_last_heard(self):
        self.handoff(3, change="T-012")
        self.session(self.main, SID, minutes_ago=1, started_hours_ago=2)
        self.presence(SID, 3)
        got = swarm_chat.answer(self.factory, "who took my hand-off?", self.p, "developer")
        self.assertIn("Claude Code 1a2b3c4d took", got["answer"])
        self.assertIn("heard 3 min ago", got["answer"])
        self.assertEqual(got["propose"][0]["args"]["op"], "nudge_agent")
        self.assertEqual(got["propose"][0]["args"]["session"], "1a2b3c4d")
        seen = swarm_chat.answer(self.factory, "when did Claude Code last check in?", self.p, "developer")
        self.assertIn("last checked in 3 min ago", seen["answer"])
        self.assertEqual(seen["propose"], [])

    def test_FR_SWV1_AC_2_the_lanes_chart_takes_a_lead_per_row_and_the_agents_card_uses_it(self):
        lanes = (ROOT / "cockpit" / "static" / "timelanes.js").read_text(encoding="utf-8")
        self.assertIn("row.lead", lanes)
        self.assertIn("minmax(", lanes)
        agents = (ROOT / "cockpit" / "static" / "swarm_agents.js").read_text(encoding="utf-8")
        for needle in ('"data-id": "sw-agents"', "lead:", "heartbeat", "kind === \"handoff\""):
            self.assertIn(needle, agents)
        css = (ROOT / "cockpit" / "static" / "swarm.css").read_text(encoding="utf-8")
        self.assertIn(".sw-agents .tl-grid", css)
        self.assertIn("flex-direction: column", css)

    def test_FR_SWV1_AC_2_reading_writes_nothing(self):
        self.handoff(3)
        self.session(self.main, SID, minutes_ago=1, started_hours_ago=2)
        before = tree(self.factory.home)
        swarm_plus.view(self.p, "24h")
        swarm_chat.answer(self.factory, "when did claude code last check in", self.p, "developer")
        self.assertEqual(tree(self.factory.home), before)


if __name__ == "__main__":
    unittest.main()
