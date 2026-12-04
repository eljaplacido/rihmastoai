"""The Knowledge graph as an organic map (docs/guides/knowledge-graph.md; requirement FR-GRV2, the owner's FB-0019).

On a game-shaped project (tests/graph_map_fixture.py): what the project holds is drawn beside Rihmasto's records
(AC-1); its records cluster by area, by links, by time, by kind, by project, by named group and by who decided,
deterministically, with each cluster's coverage and a reason in words (AC-2); what is missing is a dashed placeholder
with the fix Rihma proposes, and the fixes and the scorecard read the same rules (AC-3); a node reads in depth: every
link, what it rests on, what rests on it, its history (AC-4); a cluster is formalized as a named group or a change,
signed (AC-5); Ask Rihma answers the map's questions from the records (AC-6). The browser drive is
tests/test_ui_graph_map.py.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich, stub  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_ops, fixes, fixes_hub, graph_chat, graph_cluster, graph_gaps, graph_groups  # noqa: E402
from kernel import graph_node, scorecard  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.graph_view import factory_view, parse_filters, project_found, project_view  # noqa: E402


def _node(n_id, kind="requirement", **more):
    return {"id": n_id, "node": n_id, "kind": kind, "family": "asked", "short": n_id, "label": n_id, "state": "open",
            "issues": [], "detail": {}, "pid": "p", "project": "P", **more}


class ContextTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV2_AC_1_what_the_project_holds_is_drawn_beside_rihmastos_records(self):
        view = project_view(self.p, parse_filters({"limit": "2000"}))
        kinds = {n["kind"] for n in view["nodes"]}
        self.assertTrue({"requirement", "area", "document", "native_rule", "native_finding", "test_file",
                         "assessment_check"} <= kinds, kinds)
        by = {n["id"]: n for n in view["nodes"]}
        self.assertEqual(by["rule:ford.cross"]["family"], "where")
        self.assertEqual(by["rule:ford.cross"]["record"], "apps/game/data/laws/ford.json:3")
        self.assertIn("finding:bug.ford.splash", by)                      # the open finding
        self.assertNotIn("finding:bug.bow.string", by)                    # a fixed one is not drawn
        self.assertEqual(by["check:cicd.pinned_actions"]["issues"], ["check_failed"])
        self.assertEqual(by["check:secrets.none"]["state"], "closed")
        edges = {(e["from"], e["rel"], e["to"]) for e in view["edges"]}
        self.assertIn(("rule:ford.cross", "lives_in", "area:apps/game/data"), edges)
        self.assertIn(("rule:ford.cross", "tested_by_file", "file:tests/laws/ford_test.gd"), edges)
        self.assertIn(("rule:ford.wade", "tested_by_file", "file:tests/laws/ford_test.gd"), edges)   # one file, two
        self.assertIn(("check:cicd.pinned_actions", "evidence_in", "area:.github"), edges)
        self.assertIn(("doc:docs/design.md", "lives_in", "area:docs"), edges)
        placed = [e for e in view["edges"] if e["rel"] == "lives_in"]
        self.assertTrue(all(e["origin"] == "convention" for e in placed))      # placed by rule, drawn dotted
        # the layers choose what is drawn; none named is every layer
        only = project_view(self.p, parse_filters({"layers": "governed", "limit": "2000"}))
        self.assertFalse({n["kind"] for n in only["nodes"]} & {"area", "native_rule", "assessment_check", "gap"})
        with self.assertRaises(ValueError):
            parse_filters({"layers": "everything"})
        with self.assertRaises(ValueError):
            parse_filters({"cluster": "colour"})

    def test_FR_GRV2_AC_1_titles_are_cleaned_and_nothing_is_written(self):
        self.p.write("native_read.json", {"requirements": [{"ref": "x.key", "title": "api_key=" + "0" * 30,
                                                            "path": "apps/game/data/x.json", "line": 1}],
                                          "findings": []})
        before = sorted(str(p) for p in Path(self.p.dir).rglob("*"))
        view = project_view(self.p, parse_filters({"limit": "2000"}))
        rule = next(n for n in view["nodes"] if n["id"] == "rule:x.key")
        self.assertIn("hidden", rule["label"])
        self.assertEqual(sorted(str(p) for p in Path(self.p.dir).rglob("*")), before)


class ClusterTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def clusters(self, mode, **query):
        return project_view(self.p, parse_filters({"cluster": mode, "limit": "2000", **query}))

    def test_FR_GRV2_AC_2_the_records_cluster_by_area_with_each_clusters_coverage_and_why(self):
        view = self.clusters("auto")
        self.assertEqual(view["mode"], "area")                    # a project whose areas were read opens by area
        by = {c["key"]: c for c in view["clusters"]}
        data = by["apps/game/data"]
        self.assertEqual((data["testable"], data["tested"]), (3, 2))     # bow.draw names no test
        self.assertEqual(data["activity_30d"], 4)
        busy = by["apps/game/scripts"]
        self.assertEqual(busy["items"], 0)
        self.assertGreaterEqual(busy["gap_score"], 6)                   # moved, nothing captured, one missing
        self.assertEqual(busy["fixes"], ["graph.active_uncaptured"])
        self.assertEqual(by[".github"]["failed_checks"], 1)
        self.assertIn("apps/game/data area of the code", data["why"])
        self.assertEqual(sorted(view["clusters"], key=lambda c: -c["gap_score"])[0]["key"], "apps/game/scripts")
        loose = by["Not placed in an area"]       # 4 requirements with no test, each with its placeholder
        self.assertEqual((loose["untested"], loose["gap_score"]), (4, 4), "a missing test is counted once")
        ids = {n["id"]: n["cluster"] for n in view["nodes"]}
        self.assertEqual(ids["rule:ford.cross"], data["id"])
        found = self.clusters("area", q="ford")                       # a search keeps each record in its area
        self.assertEqual({c["key"] for c in found["clusters"]}, {"apps/game/data", "tests", "docs"})   # rules, file, bug
        self.assertTrue(all(c["slot"] in range(8) for c in view["clusters"]))

    def test_FR_GRV2_AC_2_every_mode_and_the_same_clusters_on_every_read(self):
        for mode in graph_cluster.MODES[1:]:
            with self.subTest(mode):
                one, two = self.clusters(mode), self.clusters(mode)
                self.assertEqual(one["mode"], mode)
                self.assertEqual([c["id"] for c in one["clusters"]], [c["id"] for c in two["clusters"]])
                self.assertEqual(sum(c["size"] for c in one["clusters"]), one["counts"]["matching"])
                self.assertTrue(all(c["why"] for c in one["clusters"]))
        kinds = {c["key"] for c in self.clusters("kind")["clusters"]}
        self.assertTrue({"asked", "where", "gap"} <= kinds, kinds)
        persona = {c["key"] for c in self.clusters("persona")["clusters"]}
        self.assertIn("business_owner", persona)                       # the answer Aino gave as a business owner

    def test_FR_GRV2_AC_2_a_person_who_signed_everything_never_swallows_the_map(self):
        nodes = {"person:a": _node("person:a", "person")}
        edges = []
        for i in range(50):
            d, r = f"D-{i}", f"R-{i}"
            nodes[d], nodes[r] = _node(d, "decision"), _node(r)
            edges += [{"from": d, "to": "person:a", "rel": "signed_by"}, {"from": r, "to": d, "rel": "decided_by"}]
            if i % 10:
                edges.append({"from": r, "to": f"R-{i - 1}", "rel": "derived_from"})
        got = graph_cluster.communities(nodes, edges)
        self.assertEqual(got, graph_cluster.communities(dict(reversed(nodes.items())), list(reversed(edges))))
        self.assertGreaterEqual(len(set(got.values())), 5)              # ten chains, not one blob around the person

    def test_FR_GRV2_AC_2_time_buckets_fit_the_span(self):
        def keys(*ats):
            nodes = {f"n{i}": _node(f"n{i}", at=at) for i, at in enumerate(ats)}
            return set(graph_cluster.assign(nodes, [], "time").values())
        self.assertIn("2026-11-01 06:00", keys("2026-11-01T07:00:00Z", "2026-11-01T20:00:00Z"))       # 6 hours
        self.assertIn("2026-11-30", keys("2026-11-01T07:00:00Z", "2026-11-30T20:00:00Z"))             # a day
        self.assertIn("2026-11", keys("2025-01-01T07:00:00Z", "2026-11-30T20:00:00Z"))                # a month
        self.assertIn(graph_cluster.NO_TIME, keys("2026-11-01T07:00:00Z", None))


class GapsTest(FactoryTestCase):
    def test_FR_GRV2_AC_3_what_is_missing_is_a_placeholder_with_its_fix_and_the_scorecard_reads_the_same(self):
        p, s = rich(self), stub(self)
        view = project_view(p, parse_filters({"limit": "2000"}))
        ghost = next(n for n in view["nodes"] if n["kind"] == "gap")
        self.assertTrue(ghost["label"].startswith("Missing: what apps/game/scripts must do"))
        self.assertEqual(ghost["detail"]["fix"], "graph.active_uncaptured")
        self.assertEqual([g["id"] for g in view["gaps"]], ["graph.active_uncaptured", "graph.untested"])
        self.assertEqual(project_view(s, parse_filters({}))["gaps"][0]["id"], "graph.starter_only")
        hidden = project_view(p, parse_filters({"layers": "governed,native,areas,assessment", "limit": "2000"}))
        self.assertFalse([n for n in hidden["nodes"] if n["kind"] == "gap"])     # never without the gaps layer
        made = {f.id: f for f in graph_gaps.provide(self.factory)}
        self.assertEqual(set(made), {"graph.active_uncaptured", "graph.starter_only", "graph.untested"})
        capture = made["graph.active_uncaptured"]
        self.assertEqual((capture.op, capture.projects), ("file_change", [p.pid]))
        self.assertIn("apps/game/scripts (23 changes in 30 days)", capture.args[p.pid]["text"])
        self.assertTrue(all(f.op in assistant_ops.OPS and fixes._usable(f) is None for f in made.values()))
        ranked = {r["id"] for r in fixes_hub.suggest(self.factory)}
        self.assertTrue({"graph.active_uncaptured", "graph.starter_only"} <= ranked)   # the area is in Rihma suggests
        grid = scorecard.grid(self.factory, area="graph")
        rows = {r["project"]: r["cells"] for r in grid["rows"]}
        self.assertEqual(rows[p.pid]["busy"]["state"], "look")
        self.assertEqual(rows[p.pid]["busy"]["fix"], "graph.active_uncaptured")
        self.assertEqual((rows[p.pid]["traced"]["state"], rows[p.pid]["traced"]["fix"]), ("look", "graph.untested"))
        self.assertEqual((rows[p.pid]["own_rules"]["state"], rows[p.pid]["own_rules"]["count"]), ("ok", 3))
        self.assertEqual(rows[s.pid]["records"]["state"], "gap")
        self.assertEqual(rows[s.pid]["records"]["fix"], "graph.starter_only")
        self.assertTrue(all(c["evidence_href"].startswith(f"#/p/{pid}/") for pid, cells in rows.items()
                            for c in cells.values() if c["evidence_href"]))

    def test_FR_GRV2_AC_3_a_project_never_read_by_area_says_so_with_its_fix(self):
        p = self.new(title="Plain service")
        p.write("adopted.json", {"origin": {"kind": "local"}})
        cells = {c: v for c, v in scorecard.grid(self.factory, area="graph", project=p.pid)["rows"][0]["cells"].items()}
        self.assertEqual(cells["areas"]["state"], "not_measured")
        self.assertEqual(cells["areas"]["fix"], "graph.areas_not_read")
        self.assertIn("never read by area", cells["areas"]["why"])
        ids = {f.id: f for f in graph_gaps.provide(self.factory, p)}
        self.assertEqual(ids["graph.areas_not_read"].op, "read_areas")


class NodeAndGroupTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV2_AC_4_a_node_in_depth_every_link_what_it_rests_on_and_its_history(self):
        got = graph_node.detail(self.p, "R-1")                         # an alias is read as its node
        self.assertEqual(got["node"]["kind"], "requirement")
        near = {x["kind"] for x in got["upstream"] + got["downstream"]}
        self.assertTrue({"request", "criterion"} <= near, near)          # what it rests on, and what rests on it
        self.assertTrue(got["trail"] and all(t["seq"] for t in got["trail"]))
        self.assertIn("spec_written", [t["kind"] for t in got["trail"]])
        rule = graph_node.detail(self.p, "rule:ford.cross")
        self.assertEqual({(x["rel"], x["other"]["id"]) for x in rule["links"]},
                         {("lives_in", "area:apps/game/data"), ("tested_by_file", "file:tests/laws/ford_test.gd")})
        self.assertEqual(rule["source"], {"path": "apps/game/data/laws/ford.json", "line": 3})
        with self.assertRaises(KeyError):
            graph_node.detail(self.p, "R-99")
        status, body, _ = self.call("GET", f"/api/projects/{self.p.pid}/graph/node?id=R-99")
        self.assertEqual((status, body["outcome"]), (200, "not_found"))
        status, body, _ = self.call("GET", f"/api/projects/{self.p.pid}/graph/node?id=rule:ford.cross")
        self.assertEqual((status, body["outcome"], body["links_total"]), (200, "answered", 2))

    def test_FR_GRV2_AC_5_a_cluster_is_named_as_a_group_signed_and_then_groups_the_map(self):
        with self.assertRaises(DecisionRefused):
            graph_groups.name(self.p, name="Ford", members=["rule:ford.cross"], person=" ", persona="developer")
        with self.assertRaises(ValueError):
            graph_groups.name(self.p, name="Ford", members=["rule:nope"], person="Aino", persona="developer")
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/graph/groups",
                                    {"name": "Ford crossing", "members": ["rule:ford.cross", "rule:ford.wade", "R-1"],
                                     "person": "Aino", "persona": "product_owner"})
        self.assertEqual(status, 201, body)
        self.assertEqual(body["group"]["id"], "G-1")
        self.assertIn("R-1@v1", body["group"]["members"])
        event = self.p.ledger().of_kind("group_named")[-1]["event"]["payload"]
        self.assertEqual((event["name"], event["members"], event["person"]), ("Ford crossing", 3, "Aino"))
        view = project_view(self.p, parse_filters({"cluster": "group", "limit": "2000"}))
        ford = next(c for c in view["clusters"] if c["key"] == "Ford crossing")
        self.assertEqual(ford["size"], 4)                              # the group node and its three members
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/graph/groups",
                                    {"name": "Ford crossing", "members": ["rule:ford.cross"], "person": "Aino",
                                     "persona": "product_owner"})
        self.assertEqual((status, body["group"]["members"]), (201, ["rule:ford.cross"]))
        self.assertEqual(len(self.p.ledger().of_kind("group_changed")), 1)
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/graph/groups",
                                    {"name": "x", "members": ["rule:nope"], "person": "Aino", "persona": "developer"})
        self.assertEqual(status, 400, body)


class AskTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_GRV2_AC_6_ask_rihma_answers_the_maps_questions_from_the_records(self):
        got = graph_chat.first(self.factory, "Group the graph of Trail game by area", None, "developer")
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/graph?cluster=area", "control": "graph_cluster"})
        self.assertIn("apps/game/data", got["answer"])
        weak = graph_chat.first(self.factory, "Which area of Trail game is least covered?", None, "product_owner")
        self.assertTrue(weak["answer"].startswith("Least covered in Trail game"), weak["answer"])
        self.assertLess(weak["answer"].index("apps/game/scripts"), weak["answer"].index("apps/game/data")
                        if "apps/game/data" in weak["answer"] else 10 ** 6)
        self.assertEqual([x["args"]["op"] for x in weak["propose"]], ["apply_fixes", "apply_fixes"])
        self.assertEqual(weak["propose"][0]["args"]["fixes"], ["graph.active_uncaptured"])
        missing = graph_chat.first(self.factory, "What is missing in the knowledge graph?", self.p, "developer")
        self.assertIn("apps/game/scripts", missing["answer"])
        form = graph_chat.first(self.factory, "Formalize the apps/game/data cluster as 'Ford laws'", self.p,
                                "product_owner")
        ops = {x["args"]["op"]: x["args"] for x in form["propose"]}
        self.assertEqual(set(ops), {"name_group", "file_change"})
        self.assertEqual(ops["name_group"]["name"], "Ford laws")
        self.assertIn("rule:ford.cross", ops["name_group"]["members"])
        self.assertIn("ford.cross", ops["file_change"]["text"])
        self.assertEqual(ops["name_group"]["call"]["path"], f"/api/projects/{self.p.pid}/graph/groups")
        across = graph_chat.first(self.factory, "Which projects' knowledge is least captured?", None, "developer")
        self.assertEqual(across["navigate"]["route"], "#/graph?cluster=project")    # across projects: their depth
        self.assertIn("Trail game", across["answer"])
        everywhere = graph_chat.answer(self.factory, None, "Where is coverage weakest?", "developer")
        self.assertEqual(everywhere["navigate"]["route"], "#/graph?cluster=project")
        self.assertIsNone(graph_chat.first(self.factory, "How do I pause the project?", self.p, "developer"))

    def test_FR_GRV2_AC_6_why_are_these_together_answers_for_a_cluster_of_every_mode(self):
        """The cluster card's Ask Rihma button names the cluster, its mode and its id (M-228): every mode's clusters
        answer, long and dotted labels too; without the mode, the cluster is found by its name in any mode."""
        asked = 0
        for mode in ("area", "community", "time", "kind", "persona", "group", "project"):
            view = project_view(self.p, parse_filters({"cluster": mode, "audience": "assistant", "limit": "60"}))
            self.assertEqual(view["outcome"], "answered", mode)
            for c in view["clusters"]:
                q = f"Why are the records of the {c['label']} cluster together (grouped by {mode}, {c['id']})?"
                got = graph_chat.first(self.factory, q, self.p, "developer")
                self.assertIsNotNone(got, q)
                self.assertEqual((got["answer"], got["sources"]), (c["why"], [c["id"]]), q)
                self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/graph?cluster={mode}", q)
                asked += 1
        self.assertGreater(asked, 20)
        for label in ("apps/game/data", ".github", "Unlinked: where it lives in the project", "Around R-3 v1",
                      "Who decided, and what changed"):
            q = f"Why are the records of the {label} cluster together?"
            got = graph_chat.first(self.factory, q, self.p, "developer")
            self.assertIsNotNone(got, q)
            self.assertTrue(got["sources"] and got["answer"], q)
        got = graph_chat.first(self.factory, "Why are Around R-3 v1 together by links?", self.p, "developer")
        self.assertTrue(got["sources"][0].startswith("community:"), got)
        # a label ending in a question mark (a question node's text) is still found by the cluster's id
        view = project_view(self.p, parse_filters({"cluster": "community", "audience": "assistant", "limit": "60"}))
        c = view["clusters"][0]
        q = f"Why are the records of the Around Who pays? cluster together (grouped by community, {c['id']})?"
        got = graph_chat.first(self.factory, q, self.p, "developer")
        self.assertIsNotNone(got, q)
        self.assertEqual((got["answer"], got["sources"]), (c["why"], [c["id"]]))
        # a short label never matches inside another word ("It" in "with")
        self.assertIsNone(graph_chat.why_answer(self.factory, self.p, "Why are the records with nothing together?"))


class AcrossTest(FactoryTestCase):
    def test_FR_GRV2_AC_2_across_projects_one_cluster_per_project_and_each_projects_depth(self):
        p, s = rich(self), stub(self)
        view = factory_view(self.factory, parse_filters({"limit": "2000"}))
        self.assertEqual(view["mode"], "project")
        keys = {c["key"] for c in view["clusters"]}
        self.assertTrue({"Trail game", "Stock levels service"} <= keys, keys)
        depth = {d["project"]: d for d in view["depth"]}
        self.assertTrue(depth[s.pid]["starter_only"])
        self.assertEqual(depth[p.pid]["layers"]["native"], 5)            # 3 rules, 1 open finding, 1 test file
        self.assertEqual([f["id"] for f in depth[s.pid]["fixes"]], ["graph.starter_only"])
        self.assertIsNotNone(project_found(p))


if __name__ == "__main__":
    unittest.main()
