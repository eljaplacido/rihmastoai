"""What each lane of the swarm cost in its window (FR-SWV1-AC-8, M-131): measured from the session's own tokens and
Agent operations' prices, or not measured with why, never $0."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, ViewCase, tree  # noqa: E402

from kernel import agentops_prices, swarm_plus  # noqa: E402
from kernel.swarm_cost import PIPELINE_WHY  # noqa: E402


class CostTest(ViewCase):
    def lane(self, v: dict, key: str) -> dict:
        return next(r for r in v["lanes"] if r["key"] == key)

    def test_FR_SWV1_AC_8_an_unpriced_model_is_not_measured_with_why_never_0(self):
        self.session(self.main, SID, minutes_ago=1)
        v = swarm_plus.view(self.p, "24h")
        cost = self.lane(v, "claude-code:1a2b3c4d")["cost"]
        self.assertEqual((cost["usd"], cost["measured"]), (None, False))
        self.assertIn("claude-test-model has no price", cost["why"])
        self.assertEqual(cost["tokens"], 120_000)
        self.assertEqual(v["summary"]["cost_window"], {"usd": 0.0, "not_measured": 1})

    def test_FR_SWV1_AC_8_a_priced_model_is_measured_and_summed_in_the_window(self):
        self.session(self.main, SID, minutes_ago=1)
        agentops_prices.set_price(self.factory, model="claude-test-model", person=PERSON, persona="developer",
                                  input=1.0, output=10.0, cached=0.1)
        v = swarm_plus.view(self.p, "24h")
        cost = self.lane(v, "claude-code:1a2b3c4d")["cost"]
        self.assertTrue(cost["measured"])
        self.assertGreater(cost["usd"], 0)
        self.assertEqual(v["summary"]["cost_window"]["usd"], cost["usd"])
        self.assertEqual(v["summary"]["cost_window"]["not_measured"], 0)

    def test_FR_SWV1_AC_8_a_session_older_than_the_window_costs_nothing_in_it(self):
        self.session(self.main, SID, minutes_ago=3 * 24 * 60, started_hours_ago=74)
        agentops_prices.set_price(self.factory, model="claude-test-model", person=PERSON, persona="developer",
                                  input=1.0, output=10.0)
        v = swarm_plus.view(self.p, "7d")
        self.assertGreater(self.lane(v, "claude-code:1a2b3c4d")["cost"]["usd"], 0)
        v24 = swarm_plus.view(self.p, "24h")
        self.assertFalse(any(r.get("cost", {}).get("usd") for r in v24["lanes"]))

    def test_FR_SWV1_AC_8_pipelines_are_not_measured_and_said_so(self):
        self.failed_run()
        v = swarm_plus.view(self.p, "24h")
        pipe = next(r for r in v["lanes"] if r.get("band") == "pipelines")
        self.assertEqual(pipe["cost"]["why"], f"not measured: {PIPELINE_WHY}")
        self.assertEqual(v["summary"]["cost_window"]["not_measured"], 0)     # a pipeline is no unmeasured agent

    def test_FR_SWV1_AC_8_reading_the_cost_writes_nothing(self):
        self.session(self.main, SID, minutes_ago=1)
        before = tree(self.factory.home)
        swarm_plus.view(self.p, "24h")
        self.assertEqual(tree(self.factory.home), before)


if __name__ == "__main__":
    unittest.main()
