"""One coding session in depth (FR-SWM2-AC-7, M-147): its tokens per day, its cost or why not, and every reason it is
flagged with the evidence and the fix; asked of Rihma by its id."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, SID2, ViewCase, tree, turn  # noqa: E402

from kernel import agentops_prices, nudge, swarm_chat, swarm_lane_more  # noqa: E402

LANE = "claude-code:1a2b3c4d"


class LaneMoreTest(ViewCase):
    def spiky(self) -> None:
        path = self.session(self.main, SID, minutes_ago=1, started_hours_ago=8 * 24)
        self.usage_rows(path, [turn(self.ago(days=i), mid=f"m-{i}") for i in range(1, 8)])

    def test_FR_SWM2_AC_7_the_drawer_carries_usage_per_day_and_cost_not_measured_with_how(self):
        self.spiky()
        d = swarm_lane_more.drawer(self.p, LANE)
        self.assertEqual(len(d["usage"]["days"]), 8)
        self.assertEqual(d["usage"]["days"][self.ago(minutes=1)[:10]]["tokens"], 120_000)
        self.assertEqual((d["cost"]["measured"], d["cost"]["amount"]), (False, None))
        self.assertTrue(d["cost"]["how"])
        agentops_prices.set_price(self.factory, model="claude-test-model", person=PERSON, persona="developer",
                                  input=1.0, output=5.0)
        priced = swarm_lane_more.drawer(self.p, LANE)["cost"]
        self.assertTrue(priced["measured"])
        self.assertEqual(len(priced["by_day"]), 8)

    def test_FR_SWM2_AC_7_a_cost_spike_is_flagged_with_both_numbers(self):
        self.spiky()
        flags = swarm_lane_more.drawer(self.p, LANE)["flags"]
        spike = next(f for f in flags if f["rule"] == "cost_spike")
        self.assertEqual(spike["evidence"], "today 120,000 tokens; its 7-day median 1,160")
        self.assertEqual(spike["tone"], "warning")

    def test_FR_SWM2_AC_7_waiting_and_a_nudge_it_cannot_hear_are_flagged_with_evidence_and_fix(self):
        self.session(self.main, SID, minutes_ago=1)
        self.presence(SID, 1, waiting=True, note="Claude needs your permission to use Bash")
        nudge.create(self.p, to="claude-code", session=SID[:8], text="What is left?", person=PERSON,
                     persona="developer")
        self.clock.advance(hours=2)
        flags = swarm_lane_more.drawer(self.p, LANE)["flags"]
        self.assertEqual(flags[0]["rule"], "not_hearing")                 # the worst first
        self.assertTrue(flags[0]["fix"])
        wait = next(f for f in flags if f["rule"] == "waiting_on_you")
        self.assertEqual(wait["evidence"], "Claude needs your permission to use Bash")

    def test_FR_SWM2_AC_7_ask_rihma_why_a_session_is_flagged_and_what_it_cost(self):
        self.spiky()
        got = swarm_chat.answer(self.factory, "why is session 1a2b3c4d flagged?", self.p, "developer")
        self.assertIn("It used 120,000 tokens today", got["answer"])
        self.assertIn("Tokens per day:", got["answer"])
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/swarm?focus={LANE}", "control": "swarm_usage"})
        cost = swarm_chat.answer(self.factory, "what did the session 1a2b3c4d cost?", self.p, "developer")
        self.assertIn("has no price", cost["answer"])
        self.assertIn("price claude-test-model on Agent operations", cost["answer"])
        none = swarm_chat.answer(self.factory, "why is session ffffffff flagged?", self.p, "developer")
        self.assertIn("No session ffffffff was seen", none["answer"])

    def test_FR_SWM2_AC_7_another_session_is_not_flagged_by_this_one_and_reading_writes_nothing(self):
        self.spiky()
        self.session(self.main, SID2, minutes_ago=1)
        before = tree(self.factory.home)
        other = swarm_lane_more.drawer(self.p, "claude-code:5e6f7a8b")
        self.assertFalse(any(f["rule"] == "cost_spike" for f in other["flags"]))
        self.assertEqual(tree(self.factory.home), before)

    def test_FR_SWM2_AC_7_a_session_without_context_tokens_still_flags_waiting_cleanly(self):
        got = swarm_lane_more.flags({"lane": LANE, "harness": "claude-code", "id": SID},
                                    {"context": None, "now_doing": None}, {"level": "live"}, [],
                                    {"waiting": True, "note": "Needs permission"}, {"measured": False}, "2026-12-03")
        self.assertEqual([f["rule"] for f in got], ["waiting_on_you"])
        self.assertEqual(got[0]["evidence"], "Needs permission")

    def test_FR_SWM2_AC_7_backdated_nudge_flags_stuck_and_drawer(self):
        from kernel import swarm_plus

        self.session(self.main, SID, minutes_ago=1)
        got = nudge.create(self.p, to="claude-code", session=SID[:8], text="What is left?", person=PERSON,
                           persona="developer")
        doc = self.p.read(nudge.FILE)
        for row in doc["nudges"]:
            if row["id"] == got["id"]:
                row["at"] = self.ago(minutes=30)
        self.p.write(nudge.FILE, doc)
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual([s["rule"] for s in v["stuck"]], ["not_hearing"])
        d = swarm_lane_more.drawer(self.p, LANE)
        self.assertEqual([f["rule"] for f in d["flags"]], ["not_hearing"])
        self.assertTrue(d["flags"][0]["evidence"])
        self.assertTrue(d["flags"][0]["fix"])


if __name__ == "__main__":
    unittest.main()
