"""Your agents across projects (M-148, FR-SWM2-AC-8): the swarm's matrix says per project who works now, what is
stuck, what Rihma's model runs cost today and where the agents run, beside whether each agent hears you. Not measured
is said with why, never 0; an archived project's stuck is not applicable; Ask Rihma reads the same rows with the next
step. Two invented projects: one here with an active session, a stalled nudge and priced runs; one on another machine.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase, ServedCase  # noqa: E402

from kernel import nudge, project_archive, scorecard_swarm_more, swarm_ops_chat  # noqa: E402


class Matrix(ConnectCase):
    def setUp(self) -> None:
        super().setUp()
        scorecard_swarm_more._stuck_cache.clear()
        self.session(self.main, minutes_ago=1)
        self.away = self.new(title="Away")
        self.away.update_meta(source_kind="adopted", upstream="ssh://buildbox/srv/away")
        self.away.write("adopted.json", {"source": "ssh://buildbox/srv/away", "source_kind": "url"})

    def stall(self) -> None:
        nudge.create(self.p, to="claude-code", text="What is left?", **WHO)
        self.clock.advance(minutes=30)
        scorecard_swarm_more._stuck_cache.clear()

    def test_FR_SWM2_AC_8_the_matrix_has_who_works_stuck_cost_and_where(self):
        keys = [c.key for c in scorecard_swarm_more.columns(self.p)]
        self.assertEqual(keys, ["claude", "cursor", "nudges", "handoffs", "active", "stuck", "cost", "machine"])
        cost = next(c for c in scorecard_swarm_more.columns(self.p) if c.key == "cost")
        self.assertIn("ai_architect", cost.personas)

    def test_FR_SWM2_AC_8_a_project_here_counts_its_working_session_its_stuck_and_its_cost(self):
        self.stall()
        self.p.log("model_run", {"cost_usd": 0.42, "tokens": {"in": 100, "out": 20}})
        c = scorecard_swarm_more.cells(self.p)
        self.assertEqual((c["active"].state, c["active"].count), ("ok", 1))
        self.assertEqual(c["stuck"].state, "look")
        self.assertTrue(c["stuck"].why)
        self.assertEqual((c["cost"].state, c["cost"].label), ("ok", "$0.42 today"))
        self.assertEqual((c["machine"].state, c["machine"].label), ("ok", "this computer"))

    def test_FR_SWM2_AC_8_runs_with_tokens_and_no_price_are_not_measured_never_zero(self):
        self.p.log("model_run", {"tokens": {"in": 100, "out": 20}})
        c = scorecard_swarm_more.cells(self.p)["cost"]
        self.assertEqual(c.state, "not_measured")
        self.assertIn("no price", c.why)

    def test_FR_SWM2_AC_8_a_project_on_another_machine_names_it_and_an_archived_one_has_no_stuck(self):
        c = scorecard_swarm_more.cells(self.away)
        self.assertEqual((c["machine"].state, c["machine"].label), ("unavailable", "buildbox"))
        self.assertIn("its folder is on buildbox", c["machine"].why)
        self.assertEqual(c["active"].state, "unavailable")
        project_archive.archive(self.factory, self.away.pid, reason="moved", **WHO)
        self.assertEqual(scorecard_swarm_more.cells(self.factory.project(self.away.pid))["stuck"].state, "na")

    def test_FR_SWM2_AC_8_ask_rihma_across_projects_lists_each_with_its_state(self):
        self.stall()
        a = swarm_ops_chat.answer(self.factory, "which projects have agents working now", None, "developer")
        self.assertIn("Shop: ", a["answer"])
        self.assertIn("Away: ", a["answer"])
        self.assertIn("1 working now", a["answer"])
        self.assertIn("buildbox", a["answer"])
        self.assertEqual(a["navigate"]["route"], "#/agents")
        for q in ("what do my agents cost today across projects?", "where are my agents stuck?"):
            got = swarm_ops_chat.answer(self.factory, q, self.p, "developer")
            self.assertIsNotNone(got, q)
            self.assertEqual(got["navigate"]["control"], "swarm_matrix", (q, got))


class MatrixRoute(ServedCase):
    def test_FR_SWM2_AC_8_the_scorecard_read_carries_the_new_columns(self):
        self.session(self.main, minutes_ago=1)
        status, out = self.call("GET", "/api/scorecard?area=swarm&persona=developer")
        self.assertEqual(status, 200, out)
        keys = [c["key"] for c in out["columns"]]
        for k in ("active", "stuck", "machine"):
            self.assertIn(k, keys)


if __name__ == "__main__":
    import unittest

    unittest.main()
