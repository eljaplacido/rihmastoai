"""Ask Rihma explains a node of the Knowledge graph from its whole neighbourhood, its clusters and its trail, with a
next step from its state (FR-GRV3-AC-4, M-226; kernel/graph_node_chat.py, kernel/graph_assist.py).

On a game-shaped project (tests/graph_map_fixture.py): "explain R-1 in the knowledge graph" cites what it rests on
and what rests on it, a cluster of each grouping and an entry of its history, and since nothing tests it proposes a
change asking for its test; a project's own rule is found by its ref ("rule ford.cross", "the bow.draw rule") with
its source file and line; a node that is not there is said.
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402

from kernel import graph_node, graph_node_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class NodeChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def ask(self, q, persona="developer"):
        return ask(self.factory, q, persona=persona, project_id=self.p.pid)

    def test_FR_GRV3_AC_4_explain_a_requirement_from_its_neighbourhood_clusters_and_trail_with_a_next_step(self):
        told = self.ask("Explain R-1 in the knowledge graph")
        d = graph_node.detail(self.p, "R-1")
        said = told["answer"]
        self.assertIn(f"It rests on {len(d['upstream']) + d['upstream_more']}", said)
        self.assertIn(f"and {len(d['downstream']) + d['downstream_more']} (", said)
        self.assertIn("Kind: What was asked and agreed", said)                # a cluster of each grouping
        self.assertIn("Area: ", said)
        last = d["trail"][-1]
        self.assertIn(f"#{last['seq']} {last['kind'].replace('_', ' ')}", said)  # its history
        self.assertEqual(told["navigate"], {"route": f"#/p/{self.p.pid}/graph?focus=R-1&hops=1",
                                            "control": "graph_focus"})
        self.assertEqual([p["args"]["op"] for p in told["propose"]], ["file_change"])   # untested: ask for its test
        self.assertIn("Add a test that shows R-1", told["propose"][0]["args"]["text"])

    def test_FR_GRV3_AC_4_a_projects_own_rule_is_explained_by_its_ref(self):
        rule = self.ask("tell me about rule ford.cross in the graph")
        self.assertTrue(rule["answer"].startswith("ford.cross is a native rule"), rule["answer"])
        self.assertIn("apps/game/data/laws/ford.json:3", rule["answer"])
        self.assertIn("Area: apps/game/data", rule["answer"])
        self.assertEqual(rule["navigate"]["route"], f"#/p/{self.p.pid}/graph?focus=rule:ford.cross&hops=1")
        self.assertEqual(rule["propose"], [])                                  # a test file names it
        bow = self.ask("Explain the bow.draw rule in the knowledge graph", persona="product_owner")
        self.assertIn("bow.draw is a native rule", bow["answer"])
        self.assertEqual([p["args"]["op"] for p in bow["propose"]], ["file_change"])   # nothing tests it
        self.assertEqual(graph_node_chat.node_in("what is the apps/game/data area in the map?", self.p),
                         "area:apps/game/data")
        self.assertIsNone(graph_node_chat.node_in("tell me about ford.cross", self.p))   # no graph words: not ours
        self.assertIsNone(graph_node_chat.node_in("explain the moon base in the graph", self.p))

    def test_FR_GRV3_AC_4_a_node_that_is_not_there_is_said(self):
        gone = graph_node_chat.deep_answer(self.factory, self.p, "R-99")
        self.assertTrue(re.match(r"R-99 is not a node of Trail game", gone["answer"]), gone["answer"])
        self.assertEqual(gone["navigate"]["route"], f"#/p/{self.p.pid}/graph")
        self.assertEqual(gone["propose"], [])


if __name__ == "__main__":
    unittest.main()
