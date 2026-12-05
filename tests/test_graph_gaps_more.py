"""Two more placeholders of what is missing, with their fixes (FR-GRV2-AC-10; kernel/graph_gaps.py, graph_gaps_more.py).

On the game-shaped project (tests/graph_map_fixture.py), whose four requirements in force have no test: one request
to a coding agent names them all (never one per requirement), each gets a dashed "Missing: a test for R-1" beside
it, and applying the fix posts the request to the project's channel, signed, though no agent is connected yet.
Fifteen untested requirements get twelve placeholders and one for the rest. An attached repository that keeps its own
rule files, issues and test results (tests/native_fixture.py) with none mapped gets "Missing: the project's own
sources mapped"; detection is read once per project mark; applying the fix maps the first source found. Detection
that fails is not measured: the rule does not fire.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import native_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_channel, assistant_ops, fixes, graph_chat, graph_gaps, graph_gaps_more  # noqa: E402
from kernel import channel_consult, native_sources, scorecard  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.graph_view import parse_filters, project_found, project_view  # noqa: E402

AINO = "Aino Example"
ROOT = Path(__file__).resolve().parents[1]


def _req(n: int) -> dict:
    return {"kind": "requirement", "state": "open", "issues": ["untested"], "short": f"R-{n} v1", "node": f"R-{n}@v1",
            "detail": {}}


class UntestedTest(FactoryTestCase):
    def test_FR_GRV2_AC_10_open_requirements_with_no_test_get_one_ask_and_a_placeholder_each(self):
        p = rich(self)
        f = graph_gaps.facts(p, project_found(p))
        self.assertEqual(f["untested_ids"], ["R-1", "R-2", "R-3", "R-4"])
        rule = next(r for r in graph_gaps.rules(p, f) if r["kind"] == "untested")
        self.assertEqual((rule["op"], rule["priority"], rule["writes"]),
                         ("ask_agent", "P3", ["agent_channel.json (one request)"]))
        self.assertTrue(rule["args"]["text"].startswith(
            "@coding-agent Write tests for the criteria of R-1, R-2, R-3, R-4 (4 open requirements have no test)."))
        view = project_view(p, parse_filters({"limit": "2000"}))
        ghosts = {n["label"]: n for n in view["nodes"] if n["kind"] == "gap"}
        self.assertIn("Missing: a test for R-1", ghosts)
        self.assertEqual(ghosts["Missing: a test for R-4"]["detail"]["fix"], "graph.untested")
        linked = {(e["from"], e["to"]) for e in view["edges"] if e["rel"] == "lives_in"}
        self.assertIn((ghosts["Missing: a test for R-1"]["id"], "R-1@v1"), linked)
        made = {x.id: x for x in graph_gaps.provide(self.factory, p)}
        ask = made["graph.untested"]
        self.assertEqual((ask.op, ask.projects), ("ask_agent", [p.pid]))
        self.assertIsNone(fixes._usable(ask))
        missing = graph_chat.first(self.factory, "What is missing in the knowledge graph?", p, "developer")
        self.assertIn("4 open requirements have no test (R-1, R-2, R-3, ...)", missing["answer"])

    def test_FR_GRV2_AC_10_at_most_twelve_placeholders_and_one_for_the_rest(self):
        p = self.new(title="Many rules")
        found = {"nodes": {f"R-{n}@v1": _req(n) for n in range(15, 0, -1)}, "edges": [], "areas": None}
        got = graph_gaps.ghosts(p, found, prefix=False)
        labels = sorted(n["label"] for n in got["nodes"].values())
        self.assertEqual(len(labels), 13)
        self.assertIn("Missing: tests for 3 more requirements", labels)
        self.assertIn("Missing: a test for R-12", labels)
        self.assertNotIn("Missing: a test for R-13", labels)
        self.assertEqual(got["facts"]["untested_ids"][:3], ["R-1", "R-2", "R-3"], "in id order, not text order")
        text = graph_gaps_more.ask_text([f"R-{n}" for n in range(1, 26)])
        self.assertIn("R-20 and 5 more (25 open requirements have no test)", text)


class SourcesTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = attach(self.factory, "Board engine", repo=fx.make_repo(self.tmp / "repo"), person=AINO,
                        persona="developer")

    def test_FR_GRV2_AC_10_own_sources_found_and_none_mapped_get_a_placeholder_read_once_per_mark(self):
        real = native_sources.proposals
        with mock.patch.object(native_sources, "proposals", side_effect=real) as seen:
            f = graph_gaps.facts(self.p, project_found(self.p))
            again = graph_gaps.facts(self.p, project_found(self.p))
        self.assertEqual(seen.call_count, 1, "the repository is read once while the project stands")
        self.assertEqual(f["sources_detected"], again["sources_detected"])
        keys = [d["key"] for d in f["sources_detected"]]
        self.assertIn("requirements:rules/*", keys)
        rule = next(r for r in graph_gaps.rules(self.p, f) if r["kind"] == "sources_unmapped")
        self.assertEqual((rule["op"], rule["args"]["key"], rule["writes"]), ("map_source", keys[0],
                                                                             ["native_sources.json"]))
        self.assertIn("its own plans or test results were found (", rule["said"])
        self.assertIn("and none is mapped", rule["said"])
        view = project_view(self.p, parse_filters({"limit": "2000"}))
        self.assertIn("Missing: the project's own sources mapped",
                      [n["label"] for n in view["nodes"] if n["kind"] == "gap"])
        cell = scorecard.grid(self.factory, area="graph", project=self.p.pid)["rows"][0]["cells"]["own_rules"]
        self.assertEqual((cell["state"], cell["fix"]), ("gap", "graph.sources_unmapped"), "the scorecard offers it")
        self.assertIn("and none is mapped", cell["why"])
        self.assertIsNotNone(assistant_ops.proposal(self.factory, "map_source", {"project": self.p.pid,
                                                                                 **rule["args"]},
                                                    persona="developer", project=self.p))

    def test_FR_GRV2_AC_10_detection_that_fails_is_not_measured_and_fires_nothing(self):
        with mock.patch.object(graph_gaps_more, "_detect", side_effect=OSError("git failed")):
            graph_gaps_more._DETECTED._kept.clear()
            f = graph_gaps.facts(self.p, project_found(self.p))
        self.assertIsNone(f["sources_detected"])
        self.assertNotIn("sources_unmapped", [r["kind"] for r in graph_gaps.rules(self.p, f)])
        built = self.new(title="Built here")
        self.assertEqual(graph_gaps_more.sources_detected(built, 0), [], "a project built here: none to detect")


class ApplyTest(CockpitTestCase):
    def test_FR_GRV2_AC_10_the_fixes_run_through_their_routes_signed(self):
        p = rich(self)
        body = {"fixes": ["graph.untested"], "projects": [p.pid], "person": AINO, "persona": "developer"}
        status, out, _ = self.call("POST", "/api/fixes/apply", body)
        self.assertEqual(status, 200, out)
        self.assertEqual(len(out["applied"]), 1, out)
        posted = agent_channel.messages(p)
        self.assertEqual(len(posted), 1, "one request for every requirement, recorded with no agent connected")
        self.assertIn("R-1, R-2, R-3, R-4", posted[0]["text"])
        self.assertEqual((posted[0]["author"]["name"], posted[0]["kind"]), (AINO, "question"))
        waiting = channel_consult.waiting(p)
        self.assertEqual([w["id"] for w in waiting], [posted[0]["id"]], "it waits for the next coding agent")

        q = attach(self.factory, "Board engine", repo=fx.make_repo(self.tmp / "repo"), person=AINO,
                   persona="developer")
        body = {"fixes": ["graph.sources_unmapped"], "projects": [q.pid], "person": AINO, "persona": "developer"}
        status, out, _ = self.call("POST", "/api/fixes/apply", body)
        self.assertEqual(status, 200, out)
        self.assertEqual([s["state"] for s in native_sources.active(q)], ["mapped"])
        f = graph_gaps.facts(q, project_found(q))
        self.assertNotIn("sources_unmapped", [r["kind"] for r in graph_gaps.rules(q, f)], "mapped: it is gone")

    def test_FR_GRV2_AC_10_the_tests_asked_for_are_asked_once_and_wait_for_the_agent(self):
        p = rich(self)
        body = {"fixes": ["graph.untested"], "projects": [p.pid], "person": AINO, "persona": "developer"}
        status, out, _ = self.call("POST", "/api/fixes/apply", body)
        self.assertEqual((status, len(out["applied"])), (200, 1), out)
        again, out, _ = self.call("POST", "/api/fixes/apply", body)
        self.assertFalse(again == 200 and out.get("applied"), out)
        self.assertEqual(len(agent_channel.messages(p)), 1, "asked once: the second Apply posts nothing")
        self.assertNotIn("graph.untested", [x.id for x in graph_gaps.provide(self.factory, p)])
        on = agent_channel.messages(p)[0]["at"][:10]
        f = graph_gaps.facts(p, project_found(p))
        rule = next(r for r in graph_gaps.rules(p, f) if r["kind"] == "untested")
        self.assertIsNone(rule["op"], "nothing to apply while the request waits")
        self.assertIn(f"asked a coding agent on {on}, waiting", rule["said"])
        view = project_view(p, parse_filters({"limit": "2000"}))
        ghost = next(n for n in view["nodes"] if n["label"] == "Missing: a test for R-1")
        self.assertIsNone(ghost["detail"]["fix"], "the placeholder stays, with no fix to press")
        self.assertNotIn("graph.untested", [g["id"] for g in view["gaps"] if g["op"]])
        missing = graph_chat.first(self.factory, "What is missing in the knowledge graph?", p, "developer")
        self.assertIn(f"asked a coding agent on {on}, waiting", missing["answer"])
        self.assertNotIn(["graph.untested"], [x["args"].get("fixes") for x in missing["propose"]])
        self.assertIsNone(graph_gaps_more.asked(p, ["R-1", "R-2", "R-3", "R-4", "R-9"]),
                          "a requirement the request does not name is asked for again")
        self.assertIsNotNone(graph_gaps_more.asked(p, ["R-2", "R-4"]), "fewer still untested: still asked")

    def test_FR_GRV2_AC_10_the_map_says_what_the_fix_does(self):
        does = {c["id"]: c for c in ui_map()["controls"]}["graph_fix"]["does"]
        self.assertIn("ask a coding agent for missing tests", does)
        self.assertIn("map its own sources", does)
        guide = (ROOT / "docs" / "guides" / "knowledge-graph.md").read_text(encoding="utf-8")
        self.assertIn("Missing: a test for", guide)


if __name__ == "__main__":
    unittest.main()
