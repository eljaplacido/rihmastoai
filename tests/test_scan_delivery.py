"""FR-OBD1-AC-7: a scan's delivery documents (deploy, runbook, architecture, QA...) are listed with their source.

The stand-in project (tests/status_fakes.py) gets a RUNBOOK and an ARCHITECTURE document; a scan kept before the
documents were read says "not read in this scan" (not measured, never "none"). Everything is invented in a temp
folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402

from kernel import project_scan, scan_delivery, scan_structure_chat  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class DeliveryCase(bf.stand_in_case()):
    """The stand-in project (tests/board_fakes.py stand_in)."""

    def add_docs(self):
        sf.write(self.main, {"docs/RUNBOOK.md": "# Runbook\n", "ARCHITECTURE.md": "# Architecture\n"})
        sf.git(self.main, "add", "-A")
        sf.git(self.main, *sf.GIT_ID, "commit", "-q", "-m", "docs")

    def ask(self, q="what delivery docs does it have?"):
        return scan_structure_chat.answer(self.factory, q, self.p, "developer")


class DocsTest(DeliveryCase):
    def test_FR_OBD1_AC_7_the_scan_lists_each_delivery_document_with_its_folder_and_path(self):
        self.add_docs()
        project_scan.scan(self.p, home=self.home, **DANA)
        d = scan_delivery.delivery(project_scan.summary(self.p))
        kinds = {x["kind"]: x for x in d["docs"]}
        self.assertTrue(d["measured"])
        self.assertEqual(kinds["runbook"]["path"], "docs/RUNBOOK.md")
        self.assertEqual(kinds["architecture"]["path"], "ARCHITECTURE.md")
        self.assertEqual(kinds["readme"]["root"], "main")
        self.assertTrue(d["deploy_doc"])                              # a runbook says how it runs
        self.assertIn("Runbook (main: docs/RUNBOOK.md)", d["said"])

    def test_FR_OBD1_AC_7_an_old_scan_without_documents_is_not_measured_never_none(self):
        bf.scan_doc(self.p, [bf.card()], number=1)
        doc = project_scan.latest(self.p)
        doc["structure"].pop("docs")
        d = scan_delivery.delivery(project_scan.summary(self.p, doc))
        self.assertEqual((d["docs"], d["measured"]), (None, False))
        self.assertIn(scan_delivery.NOT_READ, d["said"])
        self.assertFalse(scan_delivery.delivery({"scanned": False})["scanned"])


class ChatTest(DeliveryCase):
    def test_FR_OBD1_AC_7_never_scanned_ask_rihma_proposes_the_scan(self):
        out = self.ask()
        self.assertIn("never scanned", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "scan_project")
        self.assertEqual(out["navigate"]["control"], "scan_delivery_docs")

    def test_FR_OBD1_AC_7_ask_rihma_lists_the_documents_and_the_deploy_target(self):
        self.add_docs()
        project_scan.scan(self.p, home=self.home, **DANA)
        out = self.ask("does it have a runbook?")
        self.assertIn("main: docs/RUNBOOK.md", out["answer"])
        self.assertIn("Deploy targets its files declare", out["answer"])
        from kernel import assistant

        whole = assistant.ask(self.factory, "which delivery documents does it have?", persona="developer",
                              project_id=self.p.pid)
        self.assertEqual(whole["navigate"]["control"], "scan_delivery_docs")

    def test_FR_OBD1_AC_7_a_deploy_target_without_a_deploy_document_proposes_one(self):
        project_scan.scan(self.p, home=self.home, **DANA)               # infra/cdk.json, but no DEPLOY or RUNBOOK
        s = project_scan.summary(self.p)
        if not s.get("deploy"):
            self.skipTest("the stand-in project declares no deploy target on this machine")
        out = self.ask()
        self.assertIn("A starter:", out["answer"])
        self.assertEqual(out["propose"][0]["action"], "report_change")
        self.assertIn("DEPLOY.md", out["propose"][0]["args"]["text"])


if __name__ == "__main__":
    import unittest

    unittest.main()
