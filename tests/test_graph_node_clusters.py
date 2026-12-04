"""A node of the Knowledge graph names the cluster it is in for each grouping (FR-GRV3-AC-4, M-226;
kernel/graph_node_clusters.py, kernel/graph_node.py ``detail``).

On a game-shaped project (tests/graph_map_fixture.py): R-1's clusters per mode are those kernel/graph_cluster.py
``assign`` gives over the whole graph, with the same ids the view's clusters carry; a project whose code was never
read by area has no area membership, a node in no named group has no group one, and once a person names a group it
does; the node route returns them.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import model  # noqa: E402
from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import graph_cluster, graph_groups, graph_node, graph_node_clusters  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.graph_view import parse_filters, project_found, project_view  # noqa: E402
from kernel.intake import intake  # noqa: E402
from kernel.spec import make_spec  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class NodeClustersTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV3_AC_4_a_nodes_clusters_per_mode_match_the_maps(self):
        got = graph_node.detail(self.p, "R-1")
        nid = got["node"]["id"]
        found = project_found(self.p)
        by_mode = {c["mode"]: c for c in got["clusters"]}
        self.assertEqual(set(by_mode), {"kind", "area", "community", "persona", "time"})   # in no named group yet
        for mode, c in by_mode.items():
            key_of = graph_cluster.assign(found["nodes"], found["edges"], mode)
            self.assertEqual(c["key"], key_of[nid], mode)
            self.assertEqual(c["size"], sum(1 for k in key_of.values() if k == c["key"]), mode)
        kind = project_view(self.p, parse_filters({"cluster": "kind", "limit": "2000"}))
        same = next(x for x in kind["clusters"] if x["key"] == by_mode["kind"]["key"])
        self.assertEqual((by_mode["kind"]["id"], by_mode["kind"]["label"]), (same["id"], same["label"]))
        self.assertEqual(by_mode["kind"]["mode_label"], "Kind")

    def test_FR_GRV3_AC_4_area_only_when_read_by_area_and_group_once_named(self):
        bare = self.new(title="Room bookings")
        intake(bare, "Book the meeting rooms without double bookings.", model=model(), requested_by="Aino")
        Canon(bare).answer("Q-001", "the team lead approves", person="Aino", persona="business_owner")
        make_spec(bare, model=model())
        modes = {c["mode"] for c in graph_node.detail(bare, "R-1")["clusters"]}
        self.assertNotIn("area", modes)
        self.assertIn("kind", modes)
        graph_groups.name(self.p, name="Ford crossing", members=["R-1", "rule:ford.cross"], person="Aino",
                          persona="product_owner")
        named = {c["mode"]: c for c in graph_node.detail(self.p, "R-1")["clusters"]}
        self.assertEqual(named["group"]["label"], "Ford crossing")
        self.assertEqual(graph_node_clusters.memberships(None, "R-1"), [])     # not measured, never a cluster of 0

    def test_FR_GRV3_AC_4_the_node_route_returns_them_and_the_details_show_them_as_chips(self):
        status, body, _ = self.call("GET", f"/api/projects/{self.p.pid}/graph/node?id=rule:ford.cross")
        self.assertEqual((status, body["outcome"]), (200, "answered"))
        area = next(c for c in body["clusters"] if c["mode"] == "area")
        self.assertEqual(area["label"], "apps/game/data")
        js = (ROOT / "cockpit" / "static" / "graph_formalize.js").read_text(encoding="utf-8")
        self.assertIn('"In clusters"', js)
        self.assertIn('"data-control": "graph_cluster"', js)


if __name__ == "__main__":
    unittest.main()
