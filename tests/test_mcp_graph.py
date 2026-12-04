"""FR-N3-AC-4 (M-230): the MCP server offers the Knowledge graph read-only: the view, a record and what depends on
it, redacted as every tool (mcp/graph_tools.py).

On a game-shaped project (tests/graph_map_fixture.py): tools/list holds rihma_graph, rihma_graph_node and
rihma_graph_depends, each marked read-only; rihma_graph answers its clusters and records; rihma_graph_node gives a
record in depth; rihma_graph_depends gives what rests on R-1 (its impact not measured before a contract), or what
R-1-AC-1 rests on; an unknown
project or record is a plain tool error; holdout content in a record is redacted, as for every tool.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402
from test_mcp import call  # noqa: E402

from kernel.store import write_json  # noqa: E402
from mcp.server import RihmaMCP, tool_list  # noqa: E402

TOOLS = ("rihma_graph", "rihma_graph_node", "rihma_graph_depends")
HELD = "zq-held-graph-6620"


class McpGraphTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)
        self.server = RihmaMCP(self.factory, person="Tessa", persona="developer", lanes_root=self.tmp / "no-lanes")

    def result(self, name, **arguments):
        answer = call(self.server, name, **arguments)
        self.assertIn("result", answer, answer)
        self.assertFalse(answer["result"]["isError"], answer)
        return answer["result"]["structuredContent"]

    def error(self, name, **arguments):
        answer = call(self.server, name, **arguments)
        self.assertTrue(answer["result"]["isError"], answer)
        return answer["result"]["content"][0]["text"]

    def test_FR_N3_AC_4_the_three_graph_tools_are_listed_read_only(self):
        listed = {t["name"]: t for t in tool_list()}
        for name in TOOLS:
            self.assertIn(name, listed)
            self.assertTrue(listed[name]["annotations"]["readOnlyHint"], name)

    def test_FR_N3_AC_4_the_view_a_record_and_what_depends_on_it(self):
        view = self.result("rihma_graph", pid=self.p.pid, cluster="area")
        self.assertEqual(view["outcome"], "answered")
        self.assertIn("apps/game/data", [c["label"] for c in view["clusters"]])
        self.assertIn("rule:ford.cross", [n["id"] for n in view["nodes"]])
        only = self.result("rihma_graph", pid=self.p.pid, layers="native")
        self.assertTrue(only["nodes"])
        self.assertLessEqual({n["kind"] for n in only["nodes"]}, {"native_rule", "native_finding", "test_file"})
        node = self.result("rihma_graph_node", pid=self.p.pid, id="R-1")
        self.assertEqual(node["node"]["kind"], "requirement")
        self.assertEqual([r["short"] for r in node["downstream"]], ["R-1-AC-1", "R-1-AC-2"])
        down = self.result("rihma_graph_depends", pid=self.p.pid, id="R-1")
        self.assertEqual((down["direction"], [r["short"] for r in down["records"]]),
                         ("down", ["R-1-AC-1", "R-1-AC-2"]))
        self.assertIn("in no contract yet", down["impact"]["not_measured"])      # no contract: never an empty 0
        up = self.result("rihma_graph_depends", pid=self.p.pid, id="R-1-AC-1", direction="up")
        self.assertIn("requirement", [r["kind"] for r in up["records"]])
        self.assertIn("no project", self.error("rihma_graph", pid="no-such"))
        self.assertIn("no node R-99", self.error("rihma_graph_node", pid=self.p.pid, id="R-99"))

    def test_FR_N3_AC_4_holdout_content_is_redacted_from_the_graph(self):
        write_json(self.p.holdouts_dir / "R-1-AC-1.json", {
            "criterion": "R-1-AC-1", "kind": "holdout", "author_role": "holdout_author",
            "steps": [{"method": "GET", "path": "/items", "expect_contains": HELD}]})
        native = self.p.read("native_read.json")
        native["requirements"][0]["title"] = f"A traveller crosses the ford only at low water {HELD}"
        self.p.write("native_read.json", native)
        answer = call(self.server, "rihma_graph_node", pid=self.p.pid, id="rule:ford.cross")
        self.assertNotIn(HELD, str(answer))

    def test_FR_N3_AC_4_rihma_graph_depends_returns_impact_for_a_compiled_contract(self):
        from test_context import planned

        p = planned(self)
        down = self.result("rihma_graph_depends", pid=p.pid, id="R-1")
        impact = down["impact"]
        self.assertNotIn("not_measured", impact, impact)
        self.assertTrue(impact["criteria"], impact)
        self.assertIn("T-001", impact["tasks_reopened"])
        self.assertIsInstance(impact["releases_carrying"], list)


if __name__ == "__main__":
    unittest.main()
