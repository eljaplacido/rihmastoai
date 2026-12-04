"""Never hide an agent that cannot be heard (FR-SWV1-AC-7, M-137): when it was last seen, waiting for its first
heartbeat after Connect, older sessions kept as hatched lanes, and what a nudge to it does (queued or can't deliver)."""

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import SID, ViewCase, serve, tree  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import assistant, swarm_chat, swarm_plus, swarm_seen  # noqa: E402


class SeenTest(ViewCase):
    def ghost(self, v: dict) -> dict:
        return next(r for r in v["lanes"] if r["key"] == "claude-code:none")

    def test_FR_SWV1_AC_7_a_ghost_lane_says_last_seen_from_the_newest_trace(self):
        self.clock.advance(days=-2)
        ch.post(self.p, author=ch.agent("claude-code", "Aino Example", "developer", "claude-code"), kind="progress",
                text="Started on the form")
        self.clock.advance(days=2)
        lane = self.ghost(swarm_plus.view(self.p, "24h"))
        self.assertEqual(lane["seen"]["said"], "Not connected, last seen 2 days ago")
        self.assertTrue(lane["off"]["note"].startswith("Not connected, last seen 2 days ago"))

    def test_FR_SWV1_AC_7_never_seen_says_never(self):
        lane = self.ghost(swarm_plus.view(self.p, "24h"))
        self.assertEqual((lane["seen"]["last_seen_at"], lane["seen"]["said"]), (None, "Not connected, never seen here"))
        self.assertIn("offline", lane["flags"])

    def test_FR_SWV1_AC_7_connected_without_a_hook_heard_waits_for_its_first_heartbeat_then_flips(self):
        self.p.log("ide_connected", {"tool": "claude", "folder": str(self.main), "level": "live", "live": True,
                                     "person": "Aino Example", "persona": "developer"})
        lane = self.ghost(swarm_plus.view(self.p, "24h"))
        self.assertEqual(lane["state"], "waiting_first")
        self.assertTrue(lane["seen"]["said"].startswith("Connected at "))
        self.assertIn("waiting for its first heartbeat", lane["seen"]["said"])
        self.clock.advance(minutes=2)
        self.now = self.now + dt.timedelta(minutes=2)
        self.presence(SID, 0)                                    # its first heartbeat
        lane = self.ghost(swarm_plus.view(self.p, "24h"))
        self.assertNotEqual(lane["state"], "waiting_first")
        self.assertEqual(lane["seen"]["said"], "Not connected, last seen just now")

    def test_FR_SWV1_AC_7_sessions_older_than_the_window_keep_a_hatched_lane(self):
        self.session(self.main, SID, minutes_ago=3 * 24 * 60, started_hours_ago=74)
        v = swarm_plus.view(self.p, "24h")
        older = next(r for r in v["lanes"] if r["key"] == "older:claude-code:1a2b3c4d")
        self.assertEqual(older["off"]["note"], "Claude Code in main: last seen 3 days ago (session 1a2b3c4d), nothing "
                                               "in this window")
        self.assertEqual(older["off"]["open"], "claude-code:1a2b3c4d")
        self.assertIn("offline", older["flags"])
        self.assertFalse(any(r["key"] == "claude-code:1a2b3c4d" for r in v["lanes"]))

    def test_FR_SWV1_AC_7_a_nudge_to_an_unconnected_agent_says_queued_or_cant_deliver(self):
        self.assertEqual(swarm_seen.delivery_word({"level": "copy_only"}),
                         "can't deliver until it is connected: copy it in or Connect it")
        self.assertEqual(swarm_seen.delivery_word({"level": "next_session"}),
                         "queued: delivers when it connects (its next session)")
        self.assertEqual(swarm_seen.delivery_word({"level": "unreachable"}),
                         "can't deliver: its folder is not on this computer")
        self.session(self.main, SID, minutes_ago=1)
        got = swarm_chat.answer(self.factory, "nudge claude code: run the full suite", self.p, "developer")
        self.assertIn("Delivery: can't deliver until it is connected", got["answer"])
        call = serve(self)
        status, out, _ = call("POST", f"/api/projects/{self.p.pid}/swarm/nudge",
                              {"to": "claude-code", "session": "1a2b3c4d", "text": "What is left?",
                               "person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 201, out)
        self.assertIn("Copy only: can't deliver until it is connected", out["said"])
        self.assertEqual(out["reach"]["delivery"], "can't deliver until it is connected: copy it in or Connect it")

    def test_FR_SWV1_AC_7_ask_rihma_lists_the_agents_it_cannot_reach_with_last_seen(self):
        self.session(self.main, SID, minutes_ago=1)
        got = assistant.ask(self.factory, "which agents can't you reach?", project_id=self.p.pid, persona="developer")
        self.assertIn("Claude Code 1a2b3c4d", got["answer"])
        self.assertIn("can't deliver until it is connected", got["answer"])
        self.assertEqual(got["propose"], [])                     # a read: Connect it only when asked to connect
        status = swarm_chat.answer(self.factory, "what are my agents doing?", self.p, "developer")
        self.assertNotIn("Not connected, never seen", status["answer"])     # a session is seen: no ghost lane

    def test_FR_SWV1_AC_7_reading_writes_nothing(self):
        self.session(self.main, SID, minutes_ago=3 * 24 * 60, started_hours_ago=74)
        before = tree(self.factory.home)
        swarm_plus.view(self.p, "24h")
        swarm_chat.answer(self.factory, "which agents can't you reach", self.p, "developer")
        self.assertEqual(tree(self.factory.home), before)


if __name__ == "__main__":
    unittest.main()
