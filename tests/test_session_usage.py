"""What each coding agent session used, day by day (FR-SWM2-AC-1, M-138): counted once per turn, read incrementally,
priced from Agent operations, and never 0 when not measured."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, SID2, ViewCase, serve, tree, turn  # noqa: E402

from kernel import agent_sessions, agentops_prices, session_usage, swarm_chat  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = 120_000          # the fixture session's own last turn: 10 + 118,990 + 500 + 500


class UsageTest(ViewCase):
    def row(self, lane: str = "claude-code:1a2b3c4d") -> dict:
        agent_sessions.clear_cache()
        return next(s for s in agent_sessions.sessions(self.p)["sessions"] if s["lane"] == lane)

    def test_FR_SWM2_AC_1_a_turn_written_per_content_block_is_counted_once_and_synthetic_is_skipped(self):
        path = self.session(self.main, SID, minutes_ago=1)
        at = self.ago(minutes=1)
        self.usage_rows(path, [turn(at, mid="m-1", req="r-1"), turn(at, mid="m-1", req="r-1"),
                               turn(at, mid="m-2", req="r-2", model="<synthetic>")])
        u = session_usage.of_session(self.row(), now=self.factory.clock.stamp())
        self.assertTrue(u["measured"])
        self.assertEqual(u["total"]["turns"], 2)                       # the fixture's turn and m-1, once
        self.assertEqual(u["total"]["tokens"], BASE + 1160)
        self.assertEqual(set(u["by_model"]), {"claude-test-model"})
        self.assertEqual(list(u["days"]), [at[:10]])

    def test_FR_SWM2_AC_1_a_later_read_parses_only_what_was_added(self):
        path = self.session(self.main, SID, minutes_ago=1)
        first = session_usage.of_session(self.row())
        offset = session_usage._cache[str(path)]["offset"]
        self.assertEqual(offset, path.stat().st_size)
        self.usage_rows(path, [turn(self.ago(minutes=0), mid="m-9", inp=1, out=1, cache_read=0, cache_write=0)])
        again = session_usage.of_session(self.row())
        self.assertEqual(again["total"]["tokens"], first["total"]["tokens"] + 2)
        self.assertGreater(session_usage._cache[str(path)]["offset"], offset)

    def test_FR_SWM2_AC_1_a_codex_session_sums_its_token_count_events(self):
        import json
        codex_id = "0199aaaa-bbbb-7ccc-8ddd-eeeeffff0001"
        folder = self.agent_home / ".codex" / "sessions" / "2026" / "12" / "03"
        folder.mkdir(parents=True)
        at = self.ago(minutes=5)
        events = [{"timestamp": at, "type": "event_msg", "payload": {"type": "token_count", "model": "codex-test",
                   "info": {"last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 400,
                                                 "output_tokens": 200}}}},
                  {"timestamp": at, "type": "event_msg", "payload": {"type": "agent_message", "message": "ok"}}]
        (folder / f"rollout-2026-12-03T10-00-00-{codex_id}.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        u = session_usage.of_session({"harness": "codex", "id": codex_id})
        self.assertTrue(u["measured"])
        self.assertEqual(u["by_model"]["codex-test"]["cache_read"], 400)
        self.assertEqual(u["total"]["tokens"], 1200)
        self.assertEqual(u["total"]["turns"], 1)

    def test_FR_SWM2_AC_1_a_tool_with_no_counts_is_not_measured_with_why_never_0(self):
        u = session_usage.of_session({"harness": "cursor", "lane": "cursor:x"})
        self.assertEqual((u["measured"], u["total"]), (False, None))
        self.assertEqual(u["why"], "Cursor keeps no token counts Rihmasto can read")
        self.assertEqual(session_usage.priced(u, self.factory)["amount"], None)

    def test_FR_SWM2_AC_1_its_cost_is_not_measured_until_the_model_is_priced_then_measured(self):
        self.session(self.main, SID, minutes_ago=1)
        u = session_usage.of_session(self.row())
        cost = session_usage.priced(u, self.factory)
        self.assertEqual((cost["measured"], cost["amount"], cost["unpriced"]), (False, None, ["claude-test-model"]))
        self.assertIn("has no price, set one on Agent operations", cost["why"])
        agentops_prices.set_price(self.factory, model="claude-test-model", person=PERSON, persona="developer",
                                  input=1.0, output=2.0, cached=0.1)
        cost = session_usage.priced(u, self.factory)
        self.assertTrue(cost["measured"])
        self.assertGreater(cost["amount"], 0)
        self.assertEqual(sum(cost["by_day"].values()), cost["amount"])

    def test_FR_SWM2_AC_1_daily_lists_seven_days_today_s_top_session_and_the_ones_not_measured(self):
        self.session(self.main, SID, minutes_ago=1)
        self.session(self.main, SID2, minutes_ago=2, tokens=200_000)
        d = session_usage.daily(self.p)
        self.assertEqual(len(d["by_day"]), 7)
        self.assertEqual(d["today"]["sessions_active"], 2)
        self.assertEqual(d["today"]["top"]["lane"], "claude-code:5e6f7a8b")
        self.assertEqual(d["by_tool"], {"claude-code": BASE + 200_000})
        self.assertIn("the most: Claude Code 5e6f7a8b", d["said"])

    def test_FR_SWM2_AC_1_ask_rihma_how_much_the_agents_used_and_how_to_price_it(self):
        self.session(self.main, SID, minutes_ago=1)
        got = swarm_chat.answer(self.factory, "how much did my agents use today?", self.p, "developer")
        self.assertIn("Today the coding agents used 120,000 tokens", got["answer"])
        self.assertIn("price claude-test-model on Agent operations", got["answer"])
        self.assertEqual(got["navigate"]["control"], "swarm_usage")
        self.assertEqual(got["propose"], [])

    def test_FR_SWM2_AC_1_the_usage_route_reads_and_writes_nothing(self):
        self.session(self.main, SID, minutes_ago=1)
        call = serve(self)
        before = tree(self.factory.home)
        status, d, _ = call("GET", f"/api/projects/{self.p.pid}/swarm/usage?days=3")
        self.assertEqual((status, len(d["by_day"])), (200, 3), d)
        self.assertEqual(call("GET", f"/api/projects/{self.p.pid}/swarm/usage?days=x")[0], 400)
        self.assertEqual(tree(self.factory.home), before)
        js = (ROOT / "cockpit" / "static" / "swarm_usage.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "swarm_usage"', js)


if __name__ == "__main__":
    unittest.main()
