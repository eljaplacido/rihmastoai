"""Knowledge coverage across projects (FR-CTX2-AC-4, kernel/context_coverage.py).

Three projects: one whose own plans are held but not given to the agents that need them, one built here with
nothing held, one archived. The gapped one sorts first; not needed is never a gap; the archived one shows only when
asked; the kept rows are served without building any pack again; a confidential project's row names no agents and
no records; the route reads and writes nothing; Ask Rihma names the worst project and its gaps.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import ContextCase  # noqa: E402

from kernel import context_coverage, context_packs, kept_answers, knowledge_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

NATIVE = {"at": "2026-11-20T00:00:00Z", "requirements": [{"id": "R-1"}, {"id": "R-2"}], "findings": [], "tasks": [],
          "results": []}


class CoverageCase(ContextCase):
    def setUp(self):
        super().setUp()
        kept_answers.forget_all()
        self.addCleanup(kept_answers.forget_all)
        self.p.write("native_read.json", NATIVE)
        self.built = self.new(title="Built quietly")
        self.old = self.new(title="Old and archived")
        archive(self.factory, self.old.pid, person="Aino Example", persona="business_owner")


class CoverageTest(CoverageCase):
    def test_FR_CTX2_AC_4_the_gapped_project_sorts_first_and_not_needed_is_never_a_gap(self):
        c = context_coverage.coverage(self.factory, "developer", wait=True)
        titles = [r["title"] for r in c["rows"]]
        self.assertEqual(titles, ["Equipment loans", "Built quietly"])
        first = c["rows"][0]
        self.assertEqual(first["cells"]["own_plans"]["state"], "gap")
        self.assertEqual(first["cells"]["own_plans"]["evidence_href"], f"#/p/{self.p.pid}/context?reach=own_plans")
        self.assertIn("2 items held but not given", first["cells"]["own_plans"]["why"])
        self.assertTrue(any(g["kind"] == "own_plans" for g in first["gaps"]))
        self.assertEqual(first["cells"]["ledger"]["state"], "ok")
        for row in c["rows"]:
            for key, cell in row["cells"].items():
                self.assertIn(cell["state"], ("ok", "look", "gap", "na", "not_measured", "failing"), (key, cell))
        quiet = c["rows"][1]
        self.assertEqual(quiet["gaps"], [])
        self.assertFalse(any(cell["state"] == "gap" for cell in quiet["cells"].values()))
        self.assertEqual(c["columns"][0]["key"], "code")             # a developer's columns lead
        tiles = {t["key"]: t for t in c["tiles"]}
        self.assertEqual((tiles["gaps"]["value"], tiles["gaps"]["of"]), (1, 2))
        self.assertEqual(tiles["ledgers"]["value"], 2)
        self.assertIn("Equipment loans", c["line"])
        # the archived project only when asked
        c = context_coverage.coverage(self.factory, None, archived=True, wait=True)
        self.assertIn("Old and archived", [r["title"] for r in c["rows"]])

    def test_FR_CTX2_AC_4_kept_rows_are_served_without_building_packs_and_a_cold_read_refreshes(self):
        context_coverage.coverage(self.factory, None, wait=True)
        context_packs._KEPT.forget()
        with mock.patch.object(context_packs, "build", side_effect=AssertionError("a pack was built")) as built:
            c = context_coverage.coverage(self.factory, None)
            self.assertEqual(built.call_count, 0)
        self.assertFalse(any(r.get("measuring") for r in c["rows"]))
        context_coverage.KEPT.forget()
        cold = context_coverage.coverage(self.factory, None)
        self.assertTrue(cold["refreshing"])
        self.assertTrue(all(r.get("measuring") for r in cold["rows"]))
        self.assertTrue(all(c["state"] == "not_measured" for r in cold["rows"] for c in r["cells"].values()))
        self.assertTrue(kept_answers.idle(60))
        warm = context_coverage.coverage(self.factory, None)
        self.assertFalse(any(r.get("measuring") for r in warm["rows"]))

    def test_FR_CTX2_AC_4_a_confidential_projects_row_names_no_agents_and_no_records(self):
        self.p.update_meta(confidential=True)
        c = context_coverage.coverage(self.factory, None, wait=True)
        row = next(r for r in c["rows"] if r["project"] == self.p.pid)
        self.assertTrue(row["confidential"])
        self.assertTrue(all(g["packs"] == [] for g in row["gaps"]))
        said = json.dumps(row)
        for label in ("Builder envelope", "Hand-off brief"):
            self.assertNotIn(label, said)
        for q in self.p.read("canon/questions.json") or []:
            self.assertNotIn(q["text"], said)

    def test_FR_CTX2_AC_4_ask_rihma_names_the_worst_project_and_its_gaps(self):
        out = ask(self.factory, "Which projects do Rihma's agents know least?", persona="ai_architect")
        self.assertEqual(out["navigate"], {"route": "#/data", "control": "data_coverage"}, out)
        self.assertIn("- Equipment loans: own plans and requirements held but not given to", out["answer"])
        self.assertIn("First step: open Equipment loans's Context", out["answer"])
        out = knowledge_chat.answer(self.factory, "what are the context gaps across projects?", None, "it")
        self.assertEqual(out["navigate"]["control"], "data_coverage")
        # "which projects does Rihma understand least" stays the freshness answer of the data area
        out = ask(self.factory, "which projects does Rihma understand least?", persona="developer")
        self.assertEqual(out["navigate"]["control"], "data_sources", out)


class RouteTest(CockpitTestCase):
    def test_FR_CTX2_AC_4_the_route_reads_and_writes_nothing(self):
        kept_answers.forget_all()
        p = self.new(title="Plain one")
        before = {str(f): f.stat().st_mtime_ns for f in p.dir.rglob("*") if f.is_file()}
        status, out, _ = self.call("GET", "/api/context/coverage?persona=it")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["explain"]["card"], "data-coverage")
        self.assertTrue(kept_answers.idle(60))
        status, out, _ = self.call("GET", "/api/context/coverage?persona=it&archived=1")
        self.assertEqual(status, 200, out)
        self.assertEqual([r["title"] for r in out["rows"]], ["Plain one"])
        self.assertTrue(out["archived"])
        self.assertEqual({str(f): f.stat().st_mtime_ns for f in p.dir.rglob("*") if f.is_file()}, before)


if __name__ == "__main__":
    unittest.main()
