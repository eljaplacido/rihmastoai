"""A saved view of the Knowledge graph keeps its grouping, layers, opened cluster and pinned places, from the UI
and from Ask Rihma; bounded and validated (FR-GRV3-AC-5, M-229; cockpit/graph_routes.py, kernel/graph_view_chat.py).

The route keeps each view's ``expand`` (at most 20 cluster ids) and ``pins`` ({node id: [x, y]}, at most 200, finite
numbers within 1e6); anything else is refused with a plain message and nothing is written. ``add_preset`` adds one
view to those the person has (the same name replaces it). Ask Rihma's "save this graph grouped by area as '...'"
proposes ``save_graph_view`` with the grouping in the query, and confirming it keeps the views already saved.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import graph_chat, graph_view_chat, parity  # noqa: E402
from kernel.assistant import ask  # noqa: E402

PERSON = {"person": "Aino Virtanen", "persona": "developer"}


class SavedViewTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def put(self, **body):
        return self.call("PUT", "/api/graph/prefs", {**PERSON, "scope": self.p.pid, **body})

    def saved(self):
        return self.call("GET", f"/api/graph/prefs?scope={self.p.pid}&person=Aino%20Virtanen")[1]["prefs"]

    def test_FR_GRV3_AC_5_a_view_keeps_its_opened_cluster_and_pinned_places(self):
        view = {"name": "Ford laws", "query": "cluster=area&layers=native,areas", "expand": ["area:4921ae71"],
                "pins": {"rule:ford.cross": [120.04, -33.5], "R-1@v1": [0, 1e6]}}
        status, out, _ = self.put(presets=[view])
        self.assertEqual(status, 200, out)
        kept = self.saved()["presets"][0]
        self.assertEqual(kept["expand"], ["area:4921ae71"])
        self.assertEqual(kept["pins"], {"rule:ford.cross": [120.0, -33.5], "R-1@v1": [0.0, 1000000.0]})
        status, out, _ = self.put(presets=[{"name": "Plain", "query": "kinds=requirement"}])
        self.assertEqual((status, out["prefs"]["presets"]), (200, [{"name": "Plain", "query": "kinds=requirement"}]))
        status, out, _ = self.put(reset=True)
        self.assertEqual((status, self.saved()["presets"]), (200, []))

    def test_FR_GRV3_AC_5_bounded_and_validated_nothing_written_when_refused(self):
        self.put(presets=[{"name": "Kept", "query": "cluster=area"}])
        many = {f"n{i}": [i, i] for i in range(201)}
        bad = [{"pins": many}, {"pins": {"R-1": ["x", 2]}}, {"pins": {"R-1": [1, 2, 3]}}, {"pins": {"R-1": [1e7, 0]}},
               {"pins": {"R-1": [True, 0]}}, {"pins": ["R-1"]}, {"expand": [f"area:{i:08x}" for i in range(21)]},
               {"expand": "area:1"}, {"expand": ["x" * 201]}]
        for extra in bad:
            status, out, _ = self.put(presets=[{"name": "Bad", "query": "", **extra}])
            self.assertEqual(status, 400, (extra if len(str(extra)) < 200 else "201 pins", out))
            self.assertIn("saved view 'Bad'", out["error"])
        self.assertEqual([p["name"] for p in self.saved()["presets"]], ["Kept"])   # nothing written
        ok = {f"n{i}": [i, -i] for i in range(200)}
        self.assertEqual(self.put(presets=[{"name": "Many", "query": "", "pins": ok}])[0], 200)

    def test_FR_GRV3_AC_5_one_view_added_keeps_the_others_and_the_same_name_replaces(self):
        self.put(presets=[{"name": "Kept", "query": "cluster=time"}, {"name": "Zones", "query": "cluster=kind"}])
        status, out, _ = self.put(add_preset={"name": "Zones", "query": "cluster=area"})
        self.assertEqual(status, 200, out)
        self.assertEqual([(p["name"], p["query"]) for p in self.saved()["presets"]],
                         [("Kept", "cluster=time"), ("Zones", "cluster=area")])
        self.assertEqual(self.put(add_preset={"name": "Bad", "query": "cluster=colour"})[0], 400)
        self.assertEqual(self.put(add_preset="Zones")[0], 400)

    def test_FR_GRV3_AC_5_ask_rihma_proposes_the_view_and_confirming_it_keeps_the_saved_ones(self):
        self.put(presets=[{"name": "Kept", "query": "cluster=time"}])
        got = graph_chat.first(self.factory, "Save this graph grouped by area as 'Game rules by zone'", self.p,
                               "developer")
        [prop] = got["propose"]
        args = prop["args"]
        self.assertEqual((args["op"], args["scope"]), ("save_graph_view", self.p.pid))
        self.assertEqual(args["add_preset"], {"name": "Game rules by zone", "query": "cluster=area"})
        self.assertEqual((args["call"]["method"], args["call"]["path"]), ("PUT", "/api/graph/prefs"))
        self.assertEqual(got["navigate"]["control"], "graph_presets")
        status, out, _ = self.call("PUT", args["call"]["path"], {**args["call"]["body"], **PERSON})
        self.assertEqual(status, 200, out)
        self.assertEqual([p["name"] for p in self.saved()["presets"]], ["Kept", "Game rules by zone"])
        self.assertEqual(graph_view_chat.query_of("save the graph with only the project's own rules by area"),
                         "cluster=area&layers=native")
        unnamed = ask(self.factory, "save this graph view", persona="developer", project_id=self.p.pid)
        self.assertIn("Name the view to save", unnamed["answer"])
        self.assertEqual(parity.CHAT["graph_presets"], ("op", "save_graph_view"))


if __name__ == "__main__":
    unittest.main()
