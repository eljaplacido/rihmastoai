"""Ask Rihma expands a cluster of the Knowledge graph in place, or collapses the map into bubbles (FR-GRV3-AC-1,
M-221; kernel/graph_bubble_chat.py, cockpit/static/graph_bubbles.js).

The route carries the bubbles: ``expand=<cluster id>`` of the cluster the words name (by its label, in the grouping
they state or the one the map resolves to), ``collapse=all`` or ``collapse=none``. A name that is no cluster lists the
clusters there are. A "why are these together" question stays the map's. The drawing itself is the browser test
tests/test_ui_graph_bubbles.py.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402

from kernel import graph_bubble_chat, graph_chat, parity  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import CONTROL_PAGES, route_ok, ui_map  # noqa: E402
from kernel.graph_view import parse_filters, project_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class BubbleChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def cluster(self, mode, key):
        view = project_view(self.p, parse_filters({"cluster": mode}))
        return next(c for c in view["clusters"] if c["key"] == key)

    def test_FR_GRV3_AC_1_expand_the_named_cluster_in_place_with_its_coverage(self):
        data = self.cluster("area", "apps/game/data")
        got = graph_chat.first(self.factory, "Expand the apps/game/data cluster", self.p, "developer")
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/graph?cluster=area&expand={data['id']}",
                                           "control": "graph_expand"})
        self.assertIn(f"{data['tested']} of {data['testable']} tested", got["answer"])
        self.assertTrue(route_ok(got["navigate"]["route"], self.factory))
        by_kind = graph_chat.first(self.factory, "Open the What was asked and agreed cluster by kind", self.p,
                                   "developer")
        asked = self.cluster("kind", "asked")
        self.assertTrue(by_kind["navigate"]["route"].endswith(f"cluster=kind&expand={asked['id']}"), by_kind)
        told = ask(self.factory, "expand the docs cluster", persona="developer", project_id=self.p.pid)
        self.assertIn(f"expand={self.cluster('area', 'docs')['id']}", told["navigate"]["route"])

    def test_FR_GRV3_AC_1_collapse_or_open_every_cluster_and_an_unknown_name_lists_them(self):
        shut = graph_chat.first(self.factory, "Collapse the map", self.p, "developer")
        self.assertEqual(shut["navigate"]["route"], f"#/p/{self.p.pid}/graph?cluster=area&collapse=all")
        self.assertIn("apps/game/data", shut["answer"])
        open_all = graph_chat.first(self.factory, "Expand all clusters", self.p, "developer")
        self.assertTrue(open_all["navigate"]["route"].endswith("collapse=none"))
        unknown = graph_chat.first(self.factory, "Expand the moon base cluster on the map", self.p, "developer")
        self.assertTrue(unknown["answer"].startswith("Name the cluster to expand"), unknown["answer"])
        self.assertIn("apps/game/scripts", unknown["answer"])
        self.assertIsNone(graph_chat.first(self.factory, "Expand the database cluster", self.p, "developer"))
        self.assertFalse(graph_bubble_chat.asks("collapse the live map"))      # another feature's words
        why = graph_chat.first(self.factory, "Why are the open requirements in the docs cluster together?", self.p,
                               "developer")
        self.assertEqual(why["navigate"]["control"], "graph_cluster")              # still the map's why
        self.assertFalse(graph_bubble_chat.asks("Formalize the apps/game/data cluster as 'Ford laws'"))
        across = graph_bubble_chat.answer(self.factory, None, "collapse the map")
        self.assertEqual(across["navigate"]["route"], "#/graph?cluster=project&collapse=all")

    def test_FR_GRV3_AC_1_expand_is_a_control_of_the_map_and_its_panel(self):
        control = next(c for c in ui_map()["controls"] if c["id"] == "graph_expand")
        self.assertIn("bubble", control["does"])
        self.assertEqual(CONTROL_PAGES["graph_expand"], ("graph", "graph_all"))
        self.assertIn("graph_expand", parity.READS)
        static = ROOT / "cockpit" / "static"
        js = "".join((static / f).read_text(encoding="utf-8") for f in ("graph.js", "graph_formalize.js",
                                                                          "graph_bubbles.js", "graph_map.js"))
        self.assertIn('"data-control": "graph_expand"', js)
        self.assertIn("export const BUBBLE_AT = 250", js)
        self.assertNotIn("style=", (static / "graph_bubbles.js").read_text(encoding="utf-8"))   # the CSP


if __name__ == "__main__":
    unittest.main()
