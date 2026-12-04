"""Ask Rihma shows or hides a layer of the Knowledge graph (FR-GRV3-AC-2, M-222; kernel/graph_layers_chat.py).

On a game-shaped project (tests/graph_map_fixture.py): the words name the layers (the project's own rules, the
assessment, areas and documents, Rihmasto's records, named groups, what is missing); "only" keeps those, "hide"
leaves them out, "show" keeps every layer. The answer counts what each named layer holds from the view itself, and
Take me there opens the map with those layers ticked. A grouping ("by area") and "what is missing" stay the map's
other answers. The filter panel's Layers carry the control the answer names.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402

from kernel import graph_chat, graph_layers_chat, parity  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import CONTROL_PAGES, route_ok, ui_map  # noqa: E402
from kernel.graph_view import parse_filters, project_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class LayersChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def count(self, layer):
        return project_view(self.p, parse_filters({"layers": layer, "limit": "1"}))["counts"]["matching"]

    def test_FR_GRV3_AC_2_only_hide_and_show_a_layer_from_the_words_with_what_it_holds_now(self):
        only = graph_chat.first(self.factory, "Show only the game's own rules in the graph", self.p, "developer")
        self.assertEqual(only["navigate"], {"route": f"#/p/{self.p.pid}/graph?layers=native",
                                            "control": "graph_layers"})
        self.assertIn(f"the project's own rules and findings: {self.count('native')} records", only["answer"])
        self.assertTrue(route_ok(only["navigate"]["route"], self.factory))
        hide = graph_chat.first(self.factory, "Hide the assessment on the map", self.p, "developer")
        self.assertEqual(hide["navigate"]["route"],
                         f"#/p/{self.p.pid}/graph?layers=governed,native,areas,groups,gaps")
        self.assertIn(f"its latest assessment's checks: {self.count('assessment')} records", hide["answer"])
        self.assertIn("leaving out its latest assessment's checks", hide["answer"])
        show = graph_chat.first(self.factory, "Show the areas and documents in the knowledge graph", self.p,
                                "developer")
        self.assertTrue(show["navigate"]["route"].endswith("layers=governed,native,areas,assessment,groups,gaps"))
        records = graph_chat.first(self.factory, "Show only the records in the graph", self.p, "developer")
        self.assertTrue(records["navigate"]["route"].endswith("?layers=governed"), records["navigate"])
        self.assertEqual(records["propose"], [])                            # a layer is a read: nothing to confirm

    def test_FR_GRV3_AC_2_the_whole_chain_answers_it_and_the_other_map_questions_stay_theirs(self):
        told = ask(self.factory, "hide the project's own rules on the map", persona="developer", project_id=self.p.pid)
        self.assertEqual(told["navigate"]["control"], "graph_layers")
        self.assertNotIn("native", told["navigate"]["route"].split("layers=")[1].split(","))
        grouped = graph_chat.first(self.factory, "Group the graph by area", self.p, "developer")
        self.assertEqual(grouped["navigate"]["control"], "graph_cluster")
        missing = graph_chat.first(self.factory, "What is missing in the knowledge graph?", self.p, "developer")
        self.assertIn("Missing in Trail game", missing["answer"])
        self.assertFalse(graph_layers_chat.asks("Show me how requirements trace to tests in the graph"))
        self.assertFalse(graph_layers_chat.asks("Put the area coverage on my Home"))
        weakest = ask(self.factory, "show the least covered areas in the graph", persona="developer",
                      project_id=self.p.pid)
        self.assertEqual(weakest["answer"],
                         graph_chat.weakest_answer(self.factory, self.p, "developer")["answer"])
        self.assertNotEqual((weakest.get("navigate") or {}).get("control"), "graph_layers")
        for q in ("show the gaps in the knowledge graph", "show gaps in the map"):
            self.assertFalse(graph_layers_chat.asks(q), q)
            gaps = graph_chat.first(self.factory, q, self.p, "developer")
            self.assertEqual(gaps["answer"], graph_chat.missing_answer(self.factory, self.p, "developer")["answer"])
        for q in ("show the clusters of areas in the graph by area", "why are these areas together in the map",
                  "show the weakest area of the graph"):
            self.assertFalse(graph_layers_chat.asks(q), q)
        hidden = graph_chat.first(self.factory, "hide the gaps in the map", self.p, "developer")
        self.assertEqual(hidden["navigate"]["control"], "graph_layers")      # hiding a layer stays a layer
        across = graph_layers_chat.answer(self.factory, None, "only the assessment in the graph")
        self.assertEqual(across["navigate"]["route"], "#/graph?layers=assessment")

    def test_FR_GRV3_AC_2_the_layers_are_a_control_on_the_map_with_its_pages_and_a_read(self):
        control = next(c for c in ui_map()["controls"] if c["id"] == "graph_layers")
        self.assertIn("filter panel", control["where"])
        self.assertEqual(CONTROL_PAGES["graph_layers"], ("graph", "graph_all"))
        self.assertIn("graph_layers", parity.READS)
        js = (ROOT / "cockpit" / "static" / "graph_panel.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "graph_layers"', js)


if __name__ == "__main__":
    unittest.main()
