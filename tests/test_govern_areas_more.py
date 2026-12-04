"""Audit or enforce for seven more areas (M-065, FR-GVA1): Health, Data, the Square, Insights, the Knowledge graph, the
Board and the agents' rules read their scorecards into governance items with evidence links; their mode says its scope
(the project's own, the platform's, the default audit); a mode change is signed and ledgered; enforce makes a failing
item a guard finding at the environment crossing, audit does not, and not measured never holds; Ask Rihma proposes the
mode in the person's words. Invented fixtures."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import enforcement_guard, govern_areas_more, govern_chat  # noqa: E402
from kernel import govern as g  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.scorecard import Cell, Column, Provider  # noqa: E402

AREAS = ("health", "data", "square", "insights", "graph", "board", "agent_rules")


def fake_provider(cells: dict[str, Cell]) -> types.SimpleNamespace:
    cols = [Column(k, k.title(), f"{k} as it should be") for k in cells]
    return types.SimpleNamespace(PROVIDER=Provider(area="fake", title="Fake", columns=lambda p: cols,
                                                   cells=lambda p: dict(cells)))


class MoreAreasTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        g.clear_cache()
        self.addCleanup(g.clear_cache)
        self.p = self.new(title="Loans")

    def faked(self, cells: dict[str, Cell]):
        real = govern_areas_more.importlib.import_module

        def load(name):
            return fake_provider(cells) if name == govern_areas_more.AREAS["health"]["provider"] else real(name)
        return mock.patch.object(govern_areas_more.importlib, "import_module", side_effect=load)

    def test_FR_GVA1_AC_1_each_area_reads_its_scorecard_into_items_with_evidence(self):
        for key in AREAS:
            self.assertIn(key, g.AREAS)
            self.assertIn(g.AREAS[key]["family"], ("quality", "governance"))
            rows = g.items(self.factory, self.p, key, fresh=True)
            self.assertNotIn("_unread", [r["key"] for r in rows], key)
            for r in rows:
                self.assertTrue(r["href"] is None or r["href"].startswith("#/"), (key, r))
        data = g.items(self.factory, self.p, "data", fresh=True)
        self.assertTrue(data and all(r["href"].startswith(f"#/p/{self.p.pid}/context") for r in data), data)
        cells = {"tests": Cell("failing", label="2 failed", why="tests: 2 failed", evidence_href="#/p/x/checks",
                               fix="health.rerun"),
                 "ci": Cell("not_measured", why="CI: not linked"), "sbom": Cell("na", why="not used")}
        with self.faked(cells):
            rows = {r["key"]: r for r in g.items(self.factory, self.p, "health", fresh=True)}
        self.assertEqual(set(rows), {"tests", "ci"})                         # not applicable is left out
        self.assertEqual((rows["tests"]["state"], rows["tests"]["href"], rows["tests"]["fix"]),
                         ("failing", "#/p/x/checks", "health.rerun"))
        self.assertEqual(rows["ci"]["state"], "not_measured")                 # kept, never failing

    def test_FR_GVA1_AC_2_the_mode_says_its_scope_and_a_change_is_signed_and_ledgered(self):
        self.assertEqual(g.mode(self.factory, self.p, "board")["scope"], "default")
        with self.assertRaises(DecisionRefused):
            g.set_mode(self.factory, self.p, "board", "enforce", person="factory", persona="developer")
        g.set_mode(self.factory, None, "board", "enforce", person="Aino", persona="it")
        board = g.mode(self.factory, self.p, "board")
        self.assertEqual((board["mode"], board["scope"]), ("enforce", "platform"))
        g.set_mode(self.factory, self.p, "board", "audit", person="Aino", persona="developer", reason="a pilot")
        now = g.mode(self.factory, self.p, "board")
        self.assertEqual((now["mode"], now["scope"], now["by"]), ("audit", "project", "Aino"))
        logged = self.p.ledger().of_kind(g.KIND)[-1]["event"]["payload"]
        self.assertEqual((logged["area"], logged["mode"], logged["scope"], logged["person"]),
                         ("board", "audit", "project", "Aino"))

    def test_FR_GVA1_AC_3_enforce_makes_a_failing_item_a_guard_finding_audit_and_not_measured_do_not(self):
        cells = {"tests": Cell("failing", label="2 failed", why="tests: 2 failed"),
                 "ci": Cell("not_measured", why="CI: not linked")}
        with self.faked(cells):
            self.assertNotIn("health: tests", " ".join(sum(g.findings(self.p).values(), [])).lower())
            g.set_mode(self.factory, self.p, "health", "enforce", person="Aino", persona="developer")
            g.clear_cache()
            found = g.findings(self.p)
            self.assertTrue(any("health: tests" in f for f in found.get("quality", [])), found)
            self.assertFalse(any("ci" in f.split(": ")[1] for f in found.get("quality", [])), found)
            self.assertIn("health: tests", " ".join(enforcement_guard.findings(self.p).get("quality", [])).lower())
        with self.faked({"ci": Cell("not_measured", why="CI: not linked")}):
            g.clear_cache()
            self.assertEqual(g.findings(self.p).get("quality", []), [])       # not measured never holds

    def test_FR_GVA1_AC_4_ask_rihma_proposes_the_mode_for_a_named_area(self):
        cases = (("enforce health on Loans", "health", "enforce"), ("only audit the board on Loans", "board", "audit"),
                 ("enforce the knowledge graph on Loans", "graph", "enforce"),
                 ("enforce agents' rules on Loans", "agent_rules", "enforce"))
        g.set_mode(self.factory, self.p, "board", "enforce", person="Aino", persona="developer")
        for question, area, mode in cases:
            got = govern_chat.answer(self.factory, question, self.p, "developer")
            prop = next(x for x in got["propose"] if x.get("action") == "act")
            self.assertEqual((prop["args"]["op"], prop["args"]["area"], prop["args"]["mode"]),
                             ("set_govern_mode", area, mode), question)
        square = govern_chat.answer(self.factory, "enforce the square on Loans", self.p, "product_owner")
        self.assertEqual(square["navigate"]["route"], f"#/square?project={self.p.pid}")

    def test_FR_GVA1_AC_5_every_view_mounts_its_panel_and_the_labels_are_said(self):
        static = Path(__file__).resolve().parent.parent / "cockpit" / "static"
        mounts = {"health.js": "health", "context.js": "data", "square_signals.js": "square", "insights.js": "insights",
                  "graph.js": "graph", "organicboard.js": "board", "agentrules.js": "agent_rules"}
        for name, area in mounts.items():
            js = (static / name).read_text(encoding="utf-8")
            self.assertIn('import { governPanel } from "./govern.js"', js, name)
            self.assertIn(f'"{area}")', js, name)
        words = (static / "govern.js").read_text(encoding="utf-8")
        for area in AREAS:
            self.assertRegex(words, rf"\b{area}: \[", area)


if __name__ == "__main__":
    unittest.main()
