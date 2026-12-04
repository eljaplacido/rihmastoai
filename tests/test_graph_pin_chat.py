"""Ask Rihma pins a grouping's coverage strip to Home (FR-GRV3-AC-3, M-224; kernel/graph_pin_chat.py,
cockpit/static/graph_widget.js).

"Put the area coverage of Trail game on my Home" proposes the layout edit Pin to Home makes: the Knowledge graph
widget with that project and ``cluster=area`` as its slice, carried by the add itself, passing the layout checks and
the cockpit's own layout route; the answer names the strip's rows now, biggest gap first. Previewed on a Home that
already holds a graph widget (cockpit/static/dashboard.js ``applyOps``, run by node), the older widget keeps its own
slice. Ask Rihma's map says what Pin to Home and Saved views do now. The widget draws the compact strip with each row's
Fix (the browser test is tests/test_ui_graph_widget.py).
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from cockpit import server as cockpit  # noqa: E402
from kernel import graph_chat, graph_pin_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import check_layout_ops, check_proposal, ui_map  # noqa: E402
from kernel.graph_view import parse_filters, project_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class PinChatTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV3_AC_3_put_a_groupings_coverage_on_home_proposes_the_widget_with_that_slice(self):
        got = graph_chat.first(self.factory, "Put the area coverage of Trail game on my Home", None, "product_owner")
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/graph?cluster=area", "control": "graph_pin"})
        [prop] = got["propose"]
        self.assertEqual(prop["action"], "layout_edit")
        ops = prop["args"]["ops"]
        self.assertIsNone(check_layout_ops(ops, list(cockpit.WIDGETS)))
        ui = {"widgets": list(cockpit.WIDGETS)}
        self.assertIsNone(check_proposal(self.factory, self.p, "product_owner", prop, ui))
        self.assertEqual(ops, [{"op": "add", "widget": "graph", "size": "M", "view": "chart",   # one op: never
                                "filter": {"project": self.p.pid, "query": "cluster=area",   # an older widget
                                           "name": "Trail game by area"}}])
        view = project_view(self.p, parse_filters({"cluster": "area"}))
        rows = graph_pin_chat.ranked(view["clusters"])
        self.assertEqual(rows[0]["key"], "apps/game/scripts")                  # the biggest gap first
        said = got["answer"]
        self.assertLess(said.index("apps/game/scripts"), said.index("apps/game/data"))
        self.assertIn("each row opens its cluster and has its Fix", said)

    def test_FR_GRV3_AC_3_the_chain_offers_it_and_the_layout_route_keeps_the_slice(self):
        told = ask(self.factory, "pin the coverage of the graph by community to my home", persona="developer",
                   project_id=self.p.pid)
        self.assertEqual([p["action"] for p in told["propose"]], ["layout_edit"])
        self.assertEqual(told["propose"][0]["args"]["ops"][0]["filter"]["query"], "cluster=community")
        widget = {"id": "graph-1", "type": "graph", "size": "M", "view": "chart",
                  "filter": told["propose"][0]["args"]["ops"][0]["filter"]}
        layout = {"v": 1, "lens": "delivery", "widgets": [widget]}
        status, out, _ = self.call("PUT", "/api/layout?persona=developer&lens=delivery",
                                   {"person": "Aino Virtanen", "layout": layout})
        self.assertEqual(status, 200, out)
        self.assertEqual(graph_pin_chat.mode_of("put the graph on my home"), "auto")
        self.assertFalse(graph_pin_chat.asks("pin this task to the board"))

    def test_FR_GRV3_AC_3_a_second_pin_adds_its_own_widget_and_keeps_the_one_already_on_home(self):
        older = {"project": self.p.pid, "query": "cluster=community", "name": "Trail game by community"}
        layout = {"v": 1, "lens": "delivery", "widgets": [
            {"id": "graph-old", "type": "graph", "size": "M", "view": "chart", "filter": older}]}
        got = graph_chat.first(self.factory, "Put the area coverage of Trail game on my Home", None, "product_owner")
        ops = got["propose"][0]["args"]["ops"]
        self.assertIsNone(check_layout_ops(ops, list(cockpit.WIDGETS)))
        self.assertTrue(check_layout_ops([{"op": "add", "widget": "graph", "filter": {"x": [1]}}], ["graph"]))
        model = [{"op": "add", "widget": "graph"}, {"op": "set_filter", "widget": "graph", "filter": ops[0]["filter"]}]
        for shape in (ops, model):          # Rihma's one op, and the two a model may write: the same preview
            out = _apply_ops(self, layout, shape)
            self.assertEqual([w["filter"] for w in out["widgets"]], [older, ops[0]["filter"]])
        removed = _apply_ops(self, layout, [{"op": "add", "widget": "graph"}, {"op": "remove", "widget": "graph"}])
        self.assertEqual([w["id"] for w in removed["widgets"]], ["graph-old"])   # the op acts on the one it added

    def test_FR_GRV3_AC_3_the_widget_draws_the_compact_strip_with_its_fix(self):
        static = ROOT / "cockpit" / "static"
        widget = (static / "graph_widget.js").read_text(encoding="utf-8")
        self.assertIn("coverageStrip(m, { rows: ROWS, compact: true", widget)
        self.assertIn("confirmFix(", widget)
        self.assertIn("WIDGET_DEFS.graph", widget)
        self.assertNotIn("WIDGET_DEFS.graph", (static / "graph.js").read_text(encoding="utf-8"))
        strip = (static / "graph_compare.js").read_text(encoding="utf-8")
        self.assertIn("const most = o.rows || SHOWN", strip)

    def test_FR_GRV3_AC_3_ask_rihmas_map_says_what_pin_to_home_and_saved_views_do_now(self):
        controls = {c["id"]: c for c in ui_map()["controls"]}
        pin = controls["graph_pin"]
        self.assertEqual(pin["does"], "adds the coverage strip of the current grouping to Home, each row with its Fix")
        self.assertIn("put the area coverage on my home", pin["synonyms"])
        self.assertIn("coverage strip on home", pin["synonyms"])
        saved = controls["graph_presets"]
        for words in ("the cluster open", "the nodes pinned in place", "save this graph grouped by area as"):
            self.assertIn(words, saved["does"])
        self.assertIn("save this graph as", saved["synonyms"])


def _apply_ops(case: unittest.TestCase, layout: dict, ops: list) -> dict:
    """The preview Ask Rihma's layout edit makes on Home: cockpit/static/dashboard.js ``applyOps``, run by node."""
    node = shutil.which("node")
    if node is None:
        case.skipTest("node is not installed")
    source = (ROOT / "cockpit" / "static" / "dashboard.js").read_text(encoding="utf-8")
    fn = re.search(r"^function applyOps\(layout, ops\) \{.*?^\}$", source, re.S | re.M).group(0)
    script = "\n".join([
        "const S = { meta: { widgets: { graph: {} } } };",
        "const WIDGET_DEFS = { graph: { views: ['chart', 'table'] } };",
        "const clone = (x) => JSON.parse(JSON.stringify(x));", fn,
        f"process.stdout.write(JSON.stringify(applyOps({json.dumps(layout)}, {json.dumps(ops)})));"])
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


if __name__ == "__main__":
    unittest.main()
