"""The swarm's summary strip (FR-SWV1-AC-1, M-132): offline lanes, failures today by Health's cause, cost today, and
the flags a tile filters the lanes, the roster and Needs you by; Ask Rihma lists the offline agents and opens the
filtered Swarm."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import SID, SID2, ViewCase, tree  # noqa: E402

from kernel import assistant, swarm_chat, swarm_plus  # noqa: E402


class StripTest(ViewCase):
    def test_FR_SWV1_AC_1_the_strip_counts_offline_lanes_and_failures_today_by_healths_cause(self):
        self.session(self.main, SID, minutes_ago=1)                 # active now
        self.session(self.main, SID2, minutes_ago=50)               # idle, nothing heard for 50 min: offline
        self.failed_run("failed")
        self.failed_run("done")
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual(v["summary"]["offline"], 1)
        self.assertEqual(v["summary"]["failures_today"], 1)
        self.assertEqual([f["outcome"] for f in v["failures_today"]], ["failed"])
        self.assertIn("1 offline", v["said"])
        self.assertIn("1 failure(s) today", v["said"])

    def test_FR_SWV1_AC_1_each_lane_carries_the_flags_the_strip_filters_by(self):
        self.session(self.main, SID, minutes_ago=1, tokens=190_000, model="claude-test[200k]")
        self.session(self.main, SID2, minutes_ago=50)
        self.presence(SID, 1, waiting=True, note="Claude needs your permission to use Bash")
        v = swarm_plus.view(self.p, "24h")
        lanes = {r["key"]: r for r in v["lanes"]}
        self.assertEqual(set(lanes["claude-code:1a2b3c4d"]["flags"]), {"active", "waiting", "stuck"})
        self.assertEqual(lanes["claude-code:5e6f7a8b"]["flags"], ["offline"])
        self.assertEqual(v["filters"]["offline"], 1)
        self.assertEqual(v["filters"]["waiting"], 1)
        self.assertTrue(all("stuck" in s["flags"] for s in v["stuck"]))
        self.assertTrue(any("waiting" in s["flags"] for s in v["stuck"]))

    def test_FR_SWV1_AC_1_a_setup_gap_is_no_failure_and_no_session_is_said_not_zero(self):
        self.p.log("check_ran", {"check": "secrets", "verdict": "not measured", "summary": "the scanner is not set up",
                                 "person": "Rihma", "persona": "developer"})
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual(v["summary"]["failures_today"], 0)
        self.assertIn("No coding agent session has been seen", v["said"])
        cost = v["summary"]["cost_today"]
        self.assertTrue(cost["measured"])                             # nothing worked today: nothing unmeasured
        ghost = next(r for r in v["lanes"] if r["band"] == "coding")
        self.assertIn("offline", ghost["flags"])
        self.assertNotIn("cost", ghost)                               # no session: no figure, never $0

    def test_FR_SWV1_AC_1_an_unpriced_session_makes_cost_today_not_measured(self):
        self.session(self.main, SID, minutes_ago=1, model="claude-unpriced-model")
        v = swarm_plus.view(self.p, "24h")
        self.assertIsNone(v["summary"]["cost_today_usd"])
        self.assertIn("claude-unpriced-model has no price", v["summary"]["cost_today"]["why"])

    def test_FR_SWV1_AC_1_an_active_cursor_session_today_makes_cost_today_not_measured(self):
        from unittest import mock

        cursor_row = {"lane": "cursor:abcd1234", "id": "abcd1234", "harness": "cursor", "harness_label": "Cursor",
                      "parsed": True, "active": True, "started_at": self.ago(minutes=20),
                      "last_active_at": self.ago(minutes=1), "folder": "main", "folder_path": str(self.main),
                      "matched_by": "Cursor opened main", "title": "Cursor workspace", "here": True,
                      "now_doing": None, "todos": [], "context": None, "tool_pending": False}
        found = {"folders": [{"path": str(self.main), "label": "main", "here": True}],
                 "installed": {"claude-code": False, "cursor": True, "codex": False, "opencode": False, "agy": False},
                 "sessions": [cursor_row], "cannot_see": []}
        with mock.patch("kernel.agent_sessions.sessions", return_value=found):
            v = swarm_plus.view(self.p, "24h")
        self.assertFalse(v["summary"]["cost_today"]["measured"])
        self.assertIsNone(v["summary"]["cost_today_usd"])
        self.assertIn("Cursor", v["summary"]["cost_today"]["why"])

    def test_FR_SWV1_AC_1_failed_flag_matches_failures_today_for_escalated_and_older_runs(self):
        self.p.log("automation_ran", {"automation": "nightly-tests", "outcome": "done", "verdict": "escalated",
                                      "summary": "needs review", "person": "Rihma", "persona": "developer"})
        v = swarm_plus.view(self.p, "24h")
        self.assertEqual(v["summary"]["failures_today"], 1)
        self.assertEqual(v["filters"]["failed"], 1)
        pipe = next(r for r in v["lanes"] if r["key"] == "au:nightly-tests")
        self.assertIn("failed", pipe["flags"])
        # Record a failed run, then advance 3 days so it is in the 7d window but NOT today
        self.failed_run("failed")
        self.clock.advance(days=3)
        self.now = self.now.__class__.fromisoformat(self.factory.clock.stamp().replace("Z", "+00:00"))
        v7 = swarm_plus.view(self.p, "7d")
        self.assertEqual(v7["summary"]["failures_today"], 0)
        self.assertEqual(v7["filters"]["failed"], 0)
        pipe7 = next(r for r in v7["lanes"] if r["key"] == "au:nightly-tests")
        self.assertNotIn("failed", pipe7["flags"])

    def test_FR_SWV1_AC_1_ask_rihma_lists_offline_agents_and_opens_the_filtered_swarm(self):
        self.session(self.main, SID, minutes_ago=1)
        self.session(self.main, SID2, minutes_ago=50, title="Fix the checkout")
        got = swarm_chat.answer(self.factory, "which agents are offline?", self.p, "developer")
        self.assertEqual(got["by"], "rule")
        self.assertIn("Claude Code 5e6f7a8b", got["answer"])
        self.assertIn("last", got["answer"])
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/swarm?filter=offline",
                                           "control": "swarm_filter"})
        failed = assistant.ask(self.factory, "what failed today in the swarm?", project_id=self.p.pid,
                               persona="developer")
        self.assertIn("Nothing failed today", failed["answer"])
        self.assertEqual(failed["navigate"]["route"], f"#/p/{self.p.pid}/swarm?filter=failed")

    def test_FR_SWV1_AC_1_reading_the_strip_writes_nothing(self):
        self.session(self.main, SID, minutes_ago=1)
        self.failed_run("failed")
        before = tree(self.factory.home)
        swarm_plus.view(self.p, "7d")
        swarm_chat.answer(self.factory, "how many agents are offline", self.p, "developer")
        self.assertEqual(tree(self.factory.home), before)


if __name__ == "__main__":
    unittest.main()
