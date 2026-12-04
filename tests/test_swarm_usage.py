"""The Live map's soil: one node per coding agent session with its daily usage (FR-SWM2-AC-1, M-138), the active ones
then the newest, up to six, then "N more sessions" to the Swarm; and Ask Rihma's usage answer with figures."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import ViewCase, tree  # noqa: E402

from kernel import agent_sessions, mycelium, swarm_chat  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def sid(i: int) -> str:
    return f"{i:x}{i:x}{i:x}{i:x}aaaa-0000-4000-8000-{i:012d}"


class SoilTest(ViewCase):
    def sessions(self, n: int) -> None:
        for i in range(1, n + 1):
            self.session(self.main, sid(i), minutes_ago=i * 10, tokens=100_000 + i * 1000)
        agent_sessions.clear_cache()

    def soil(self) -> list:
        return [n for n in mycelium._soil_agents(self.p, self.p.pid)]

    def test_FR_SWM2_AC_1_three_sessions_of_one_tool_are_three_soil_nodes_with_tokens_today(self):
        self.sessions(3)
        nodes = self.soil()
        self.assertEqual(len(nodes), 3)
        first = nodes[0]
        self.assertEqual(first["id"], f"agent_claude-code:{sid(1)[:8]}")
        self.assertEqual(first["label"], f"Claude Code {sid(1)[:8]}")
        self.assertEqual(first["metrics"]["tokens_today"], 101_000)
        self.assertEqual(first["route"], f"#/p/{self.p.pid}/swarm?focus=claude-code:{sid(1)[:8]}")
        self.assertTrue(any(o["label"] == "Transcript" for o in first["origins"]))
        edges = mycelium._edges(nodes + [{"id": "spec", "layer": "core", "state": "healthy"}])
        self.assertEqual({e["to"] for e in edges if e["from"].startswith("agent_")}, {"channel"})

    def test_FR_SWM2_AC_1_eight_sessions_are_six_nodes_and_more_to_the_swarm(self):
        self.sessions(8)
        nodes = self.soil()
        self.assertEqual(len(nodes), 7)
        more = nodes[-1]
        self.assertEqual((more["id"], more["label"], more["route"]),
                         ("agent_more", "2 more sessions", f"#/p/{self.p.pid}/swarm"))
        self.assertEqual(len(more["metrics"]["daily"]), 7)
        self.assertEqual(more["metrics"]["daily"][-1]["by_tool"]["claude-code"], sum(100_000 + i * 1000
                                                                                    for i in range(1, 9)))

    def test_FR_SWM2_AC_1_a_session_not_measured_says_none_never_0(self):
        self.sessions(1)
        row = agent_sessions.sessions(self.p)["sessions"][0]
        Path(row["transcript"]).unlink()
        agent_sessions.clear_cache()
        from unittest import mock
        with mock.patch("kernel.agent_sessions.project_view", return_value={"sessions": [row], "total": 1}):
            node = mycelium._soil_agents(self.p, self.p.pid)[0]
        self.assertIsNone(node["metrics"]["tokens_today"])

    def test_FR_SWM2_AC_1_ask_rihma_answers_usage_with_figures_and_a_route(self):
        self.sessions(2)
        got = swarm_chat.answer(self.factory, "tokens per day", self.p, "developer")
        self.assertIn("Today the coding agents used 203,000 tokens in 2 sessions", got["answer"])
        self.assertIn("Per day:", got["answer"])
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/swarm?focus=claude-code:{sid(2)[:8]}")
        self.assertEqual(got["navigate"]["control"], "swarm_usage")

    def test_FR_SWM2_AC_1_the_map_reads_and_writes_nothing_and_draws_the_daily_chart(self):
        self.sessions(2)
        before = tree(self.factory.home)
        mycelium.graph(self.p)
        self.assertEqual(tree(self.factory.home), before)
        js = (ROOT / "cockpit" / "static" / "mycelium.js").read_text(encoding="utf-8")
        for needle in ("columns(", "metrics.daily", "tokens today"):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
