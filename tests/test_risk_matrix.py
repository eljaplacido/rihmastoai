"""The risk matrix (M-012 A, FR-ITR1): an assessment's failed checks by severity and perspective, not measured counted
apart and never as 0; the Assessment view carries it, its cells filter the findings, and Ask Rihma answers where the
risks are by rule. Invented fixtures."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_assess import fixture_repo, mirrored, no_scanner  # noqa: E402

from kernel import assess, assess_cards, assess_matrix, risk_chat  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

RECORD = {"id": "AS-0003", "checks": [
    {"id": "F-1", "perspective": "security", "severity": "critical", "verdict": "failed"},
    {"id": "F-2", "perspective": "security", "severity": "critical", "verdict": "failed"},
    {"id": "F-3", "perspective": "cicd", "severity": "medium", "verdict": "failed"},
    {"id": "F-4", "perspective": "compliance", "severity": "high", "verdict": "not measured"},
    {"id": "F-5", "perspective": "compliance", "severity": "low", "verdict": "not measured"},
    {"id": "F-6", "perspective": "maintenance", "severity": "low", "verdict": "passed"},
]}


def cell(m: dict, sev: str, persp: str) -> dict:
    row = next(r for r in m["rows"] if r["severity"] == sev)
    return next(c for c in row["cells"] if c["perspective"] == persp)


class MatrixTest(unittest.TestCase):
    def test_FR_ITR1_AC_1_the_matrix_is_severity_by_perspective_with_not_measured_apart(self):
        m = assess_matrix.of(RECORD)
        self.assertTrue(m["measured"])
        self.assertEqual([r["severity"] for r in m["rows"]], ["critical", "high", "medium", "low", "info"])
        self.assertEqual([c["perspective"] for c in m["columns"]],
                         ["cicd", "maintenance", "security", "compliance", "architecture"])
        self.assertEqual(cell(m, "critical", "security")["findings"], ["F-1", "F-2"])
        self.assertEqual(cell(m, "medium", "cicd")["count"], 1)
        self.assertEqual(m["total"], 3)
        col = {c["perspective"]: c for c in m["columns"]}
        self.assertEqual((col["compliance"]["not_measured"], col["compliance"]["measured"]), (2, False))
        self.assertEqual(col["architecture"]["checked"], 0)
        self.assertFalse(col["architecture"]["measured"], "nothing checked is not measured, never 0 findings")
        said = assess_matrix.said(m)
        self.assertTrue(said.startswith("3 failed check(s)"), said)
        self.assertIn("critical x Security: 2 (F-1, F-2)", said)
        self.assertIn("Compliance (2 not measured)", said)
        self.assertIn("Next step:", said)
        self.assertIn("in Security", assess_matrix.said(m, "security"))

    def test_FR_ITR1_AC_1_an_old_record_without_checks_says_to_reassess(self):
        self.assertEqual(assess_matrix.of({"id": "AS-0001"})["measured"], False)
        self.assertIn("re-assess", assess_matrix.of({"id": "AS-0001"})["said"])
        self.assertIn("not assessed yet", assess_matrix.of(None)["said"])

    def test_FR_ITR1_AC_1_matrix_excludes_off_and_advise_structure_findings(self):
        rec = {"id": "AS-0004", "checks": [
            {"id": "F-1", "perspective": "security", "severity": "high", "verdict": "failed"},
            {"id": "F-2", "perspective": "maintenance", "severity": "medium", "verdict": "failed",
             "structure": {"convention": "test_trace", "level": "off"}},
            {"id": "F-3", "perspective": "maintenance", "severity": "medium", "verdict": "failed",
             "structure": {"convention": "gwt", "level": "advise"}},
            {"id": "F-4", "perspective": "maintenance", "severity": "low", "verdict": "failed",
             "structure": {"convention": "layout", "level": "enforce"}},
        ]}
        m = assess_matrix.of(rec)
        self.assertEqual(m["total"], 2)
        self.assertEqual(cell(m, "medium", "maintenance")["count"], 0)
        self.assertEqual(cell(m, "low", "maintenance")["findings"], ["F-4"])
        self.assertEqual(cell(m, "high", "security")["findings"], ["F-1"])

    def test_FR_ITR1_AC_1_the_view_draws_the_matrix_and_its_cells_filter_the_findings(self):
        js = (REPO_ROOT / "cockpit" / "static" / "risk_matrix.js").read_text(encoding="utf-8")
        page = (REPO_ROOT / "cockpit" / "static" / "assessment.js").read_text(encoding="utf-8")
        self.assertIn('from "./risk_matrix.js"', page)
        self.assertIn("riskMatrix(a) || riskMatrixStrip(a)", page)
        self.assertIn('"data-sev": f.severity', page)
        for word in ('"data-control": "as_risk_cell"', '"as-risk:"', "caption", "not measured"):
            self.assertIn(word, js)
        on_map = {c["id"] for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        self.assertIn("as_risk_cell", on_map)


class AssessedTest(FactoryTestCase):
    def test_FR_ITR1_AC_1_the_assessment_view_carries_the_matrix_and_ask_rihma_answers_by_rule(self):
        project = mirrored(self.factory, "Orders", fixture_repo("poor", self.tmp / "src"))
        out = risk_chat.answer(self.factory, "where are the risks?", project, "developer")
        self.assertIn("not been assessed yet", out["answer"])
        record = assess.assess(project, person="Aino", persona="developer", which=no_scanner)
        view = assess_cards.view(project)
        self.assertTrue(view["matrix"]["measured"])
        failed = sum(1 for c in record["checks"] if c["verdict"] == "failed")
        self.assertEqual(view["matrix"]["total"], failed)
        out = risk_chat.answer(self.factory, "show the risk matrix", project, "developer")
        self.assertEqual((out["by"], out["navigate"]["route"]), ("rule", f"#/p/{project.pid}/assessment"))
        self.assertIn("failed check(s)", out["answer"])
        sec = risk_chat.answer(self.factory, "what is critical in security?", project, "developer")
        self.assertTrue("in Security" in sec["answer"] or "No failed check in Security" in sec["answer"],
                        sec["answer"])
        self.assertIsNone(risk_chat.answer(self.factory, "how are the builds going", project, "developer"))

    def test_FR_ITR1_AC_1_view_and_structure_overlay_keep_matrix_matching_visible_findings(self):
        from kernel import structure_policy

        project = mirrored(self.factory, "Orders", fixture_repo("poor", self.tmp / "src"))
        assess.assess(project, person="Aino", persona="developer", which=no_scanner)
        view = structure_policy.follow_assessment(self.factory, project, assess_cards.view(project))
        visible = [c for c in view["latest"]["checks"] if c.get("verdict") == "failed"
                   and (c.get("structure") or {}).get("level") not in ("off", "advise")]
        self.assertEqual(view["matrix"]["total"], len(visible))
        all_failed = [c for c in view["latest"]["checks"] if c.get("verdict") == "failed"]
        if any((c.get("structure") or {}).get("level") in ("off", "advise") for c in all_failed):
            self.assertLess(view["matrix"]["total"], len(all_failed))
        # Also verify assess_cards.py passes out["latest"] rather than un-overlaid latest
        src = (REPO_ROOT / "kernel" / "assess_cards.py").read_text(encoding="utf-8")
        self.assertIn('of(out["latest"])', src)


if __name__ == "__main__":
    unittest.main()
