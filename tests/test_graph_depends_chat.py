"""FR-GRV2-AC-11 (M-230): Ask Rihma answers what depends on a record and shows or hides layers, with Take me there
(kernel/graph_depends_chat.py, kernel/graph_layers_chat.py).

On a game-shaped project (tests/graph_map_fixture.py): "what depends on R-1" lists its criteria and routes to the map
focused on it two hops out, with the graph's fixes proposed when what rests on it is untested; "what does R-1-AC-1
rest on" walks up; an unknown id says so with the nearest names; a dependency question naming no record stays with
the other answerers; "show the project's own rules in the graph" routes with the layers named.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402

from kernel import graph_depends_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import route_ok  # noqa: E402


class DependsChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def ask(self, q):
        return ask(self.factory, q, persona="developer", project_id=self.p.pid)

    def test_FR_GRV2_AC_11_what_depends_on_a_record_lists_what_rests_on_it_and_takes_you_there(self):
        out = self.ask("What depends on R-1?")
        self.assertIn("2 rest on R-1: R-1-AC-1 (criterion), R-1-AC-2 (criterion)", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/graph?focus=R-1&hops=2",
                                           "control": "graph_focus"})
        self.assertTrue(route_ok(out["navigate"]["route"], self.factory))
        self.assertTrue(out["propose"])
        self.assertTrue(all(p["args"]["op"] == "apply_fixes" for p in out["propose"]))
        up = self.ask("What does R-1-AC-1 rest on?")
        self.assertIn("R-1-AC-1 rests on 2: R-1 v1 (requirement), request (request)", up["answer"])
        self.assertEqual(up["propose"], [])
        unknown = self.ask("What depends on R-99?")
        self.assertIn("There is no R-99 in Trail game's graph. The nearest names: ", unknown["answer"])
        self.assertIn("R-1", unknown["answer"])
        self.assertIsNone(graph_depends_chat.answer(self.factory, self.p, "what depends on this change?",
                                                    "developer"))

    def test_FR_GRV2_AC_11_show_the_projects_own_rules_in_the_graph_routes_with_the_layers(self):
        out = self.ask("Show the project's own rules in the graph")
        route = out["navigate"]["route"]
        self.assertTrue(route.startswith(f"#/p/{self.p.pid}/graph?layers="), route)
        self.assertIn("native", route)
        self.assertEqual(out["navigate"]["control"], "graph_layers")
        self.assertIn("the project's own rules and findings", out["answer"])

    def test_FR_GRV2_AC_11_tested_downstream_does_not_claim_untested_or_attach_unrelated_fixes(self):
        from factory_fakes import good_cell, no_findings
        from kernel.compile import compile_project
        from kernel.dispatch import build_task
        from kernel.lanes import Lanes

        compile_project(self.p)
        build_task(self.p, "T-001", lanes=Lanes(self.tmp / "lanes", size=1), cell_runner=good_cell,
                   verifier_runner=no_findings)
        # R-1's criteria are tested by T-001's tests, while other graph fixes still exist in this project
        out = self.ask("What depends on R-1?")
        self.assertIn("R-1-AC-1 (criterion)", out["answer"])
        self.assertNotIn("Some of them are not tested yet", out["answer"])
        self.assertEqual(out["propose"], [])


if __name__ == "__main__":
    unittest.main()
