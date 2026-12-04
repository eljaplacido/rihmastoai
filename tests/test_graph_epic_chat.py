"""FR-GRV2-AC-9 (M-227): Ask Rihma makes an epic of a cluster on the Knowledge graph (kernel/graph_epic_chat.py).

On a game-shaped project (tests/graph_map_fixture.py) whose apps/game/data area holds three of its own rules: a
product owner asking "make an epic of the apps/game/data cluster" is proposed create_epic with the cluster's label,
its requirements and its own rules (native_refs), and confirming that call through the cockpit makes the epic,
signed; a developer is told an epic is a business owner's or product owner's and proposed to file the cluster as a
change instead; an unnamed cluster lists the clusters. The map's lasso hands the same Formalize choices a selection
(cockpit/static/graph_lasso.js), and the Make an epic button sends the rules too (graph_formalize.js).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import graph_chat, graph_epic_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASK = "Make an epic of the apps/game/data cluster"


class EpicChatTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV2_AC_9_a_product_owner_is_proposed_an_epic_of_the_cluster_with_its_own_rules(self):
        out = ask(self.factory, ASK, persona="product_owner", project_id=self.p.pid)
        [prop] = out["propose"]
        args = prop["args"]
        self.assertEqual(args["op"], "create_epic")
        self.assertEqual((args["title"], args["requirements"], args["native_refs"]),
                         ("apps/game/data", [], ["bow.draw", "ford.cross", "ford.wade"]))
        self.assertIn("3 of the project's own rules", out["answer"])
        call = args["call"]
        self.assertEqual((call["method"], call["path"]), ("POST", f"/api/projects/{self.p.pid}/epics"))
        self.assertEqual(call["body"]["native_refs"], ["bow.draw", "ford.cross", "ford.wade"])
        status, made, _ = self.call("POST", call["path"], {**call["body"], "person": "Pia Product",
                                                           "persona": "product_owner"})
        self.assertEqual(status, 201, made)
        self.assertEqual(made["epic"]["native_refs"], ["bow.draw", "ford.cross", "ford.wade"])

    def test_FR_GRV2_AC_9_a_developer_is_proposed_a_change_and_an_unnamed_cluster_lists_them(self):
        dev = graph_chat.first(self.factory, ASK, self.p, "developer")
        self.assertIn("a business owner or a product owner makes it", dev["answer"])
        self.assertEqual([p["args"]["op"] for p in dev["propose"]], ["file_change"])
        self.assertIn("ford.cross", dev["propose"][0]["args"]["text"])
        none = graph_chat.first(self.factory, "Make an epic of the moon cluster", self.p, "product_owner")
        self.assertEqual(none["propose"], [])
        self.assertIn("apps/game/data", none["answer"])
        self.assertEqual(graph_epic_chat.split(["R-2@v1", "R-10@v3", "rule:bow.draw", "area:docs"]),
                         (["R-2", "R-10"], ["bow.draw"]))

    def test_FR_GRV2_AC_9_the_map_lasso_and_make_an_epic_carry_the_rules(self):
        lasso = (ROOT / "cockpit/static/graph_lasso.js").read_text(encoding="utf-8")
        form = (ROOT / "cockpit/static/graph_formalize.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "graph_select"', lasso)
        self.assertIn("native_refs", form)
        self.assertIn("export function", form)
        self.assertNotIn("style=", lasso)
        self.assertIn("graph_lasso", (ROOT / "cockpit/static/graph_map.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
