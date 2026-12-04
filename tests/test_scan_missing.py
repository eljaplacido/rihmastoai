"""What a project is missing, each gap with a starter to copy and a change to file (FR-STA1-AC-15).

A stand-in project whose JSON backlog items carry no acceptance criteria and which deploys with CDK but keeps no
DEPLOY document: the scan flags both with their evidence; a Markdown-only work list is not measured, never flagged;
items that carry criteria raise no gap. Every gap gets a starter ({path, text}), a change text and an ask; nothing
is written into the project's folder. Ask Rihma gives the starter inline and proposes filing it as a change.
Every name here is invented.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import project_scan, scan_missing, scan_missing_chat  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


def tree(root):
    return sorted((p.relative_to(root).as_posix(), p.stat().st_size) for p in root.rglob("*")
                  if p.is_file() and ".git/" not in p.relative_to(root).as_posix() + "/"
                  and not p.relative_to(root).as_posix().startswith(".git"))


class MissingTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)

    def scan(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        return project_scan.latest(self.p)

    def test_FR_STA1_AC_15_items_without_acceptance_criteria_are_flagged_with_their_codes_and_a_starter(self):
        doc = self.scan()
        g = scan_missing.find(doc, "criteria")
        self.assertIsNotNone(g)
        self.assertEqual(g["what"], "no acceptance criteria on 5 of 5 open items")   # the backlog and the run's tasks
        self.assertEqual(g["evidence"], ["S1-2", "S1-3", "S1-4", "T-002", "T-003"])
        st = g["fix"]["starter"]
        self.assertIn("acceptance_criteria", st["text"])
        self.assertIn("S1-2", st["text"])
        self.assertIn("Given", st["text"])
        self.assertEqual(scan_missing.find(doc, "deploy_doc")["evidence"], ["AWS CDK"])
        self.assertEqual(scan_missing.find(doc, "deploy_doc")["fix"]["starter"]["path"], "DEPLOY.md")

    def test_FR_STA1_AC_15_markdown_only_work_is_not_measured_never_flagged(self):
        (self.main / "backlog.json").unlink()
        sf.git(self.main, "add", "-A")
        self.p.write("parts.json", [])                                  # the run's JSON task list is not a part
        doc = self.scan()
        out = scan_missing.gaps(doc)
        self.assertNotIn("criteria", [g["key"] for g in out["gaps"]])
        un = next(u for u in out["unmeasured"] if u["key"] == "criteria")
        self.assertIn("TASKS.md", un["paths"])
        self.assertIn("never counted as missing", un["why"])

    def test_FR_STA1_AC_15_items_with_criteria_raise_no_gap(self):
        backlog = json.loads((self.main / "backlog.json").read_text(encoding="utf-8"))
        for it in backlog["items"]:
            it["acceptance_criteria"] = ["Given a person, when they log in, then a code is sent"]
        sf.write(self.main, {"backlog.json": json.dumps(backlog)})
        doc = self.scan()
        self.assertIsNone(scan_missing.find(doc, "criteria"))
        self.assertEqual(doc["missing"], scan_missing.missing(doc))     # the kept list is the same rules as before

    def test_FR_STA1_AC_15_each_gap_has_a_starter_and_change_text_and_nothing_is_written_into_the_folder(self):
        sf.write(self.main, {".github/CODEOWNERS": ""})                 # no owners: an owners gap too
        before = tree(self.main)
        doc = self.scan()
        out = scan_missing.gaps(doc)
        self.assertTrue(out["scanned"])
        self.assertGreaterEqual(len(out["gaps"]), 2)
        for g in out["gaps"]:
            self.assertTrue(g["fix"]["change"], g)
            self.assertTrue(g["fix"]["ask"], g)
            if g["fix"].get("starter"):
                self.assertTrue(g["fix"]["starter"]["path"] and g["fix"]["starter"]["text"], g)
        self.assertEqual(tree(self.main), before)
        self.assertEqual(scan_missing.gaps(None), {"scanned": False, "gaps": [], "unmeasured": []})

    def test_FR_STA1_AC_15_ask_rihma_gives_the_starter_and_proposes_report_change(self):
        from kernel import assistant

        never = scan_missing_chat.answer(self.factory, "what is missing in Bookings?", self.p, "developer")
        self.assertIn("never scanned", never["answer"])
        self.assertEqual(never["propose"][0]["args"]["op"], "scan_project")
        self.scan()
        out = assistant.ask(self.factory, "what is missing in Bookings?", persona="developer", project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("no acceptance criteria on 5 of 5 open items", out["answer"])
        self.assertIn('Next: ask "add acceptance criteria"', out["answer"])
        add = assistant.ask(self.factory, "add acceptance criteria", persona="developer", project_id=self.p.pid)
        self.assertIn("Starter to copy into", add["answer"])
        self.assertIn("S1-2", add["answer"])
        self.assertEqual(add["navigate"]["control"], "scan_missing_starter")
        self.assertEqual([p.get("action") for p in add["propose"]], ["report_change"])
        self.assertIn("Evidence: S1-2", add["propose"][0]["args"]["text"])
        how = assistant.ask(self.factory, "how do I add a deploy doc?", persona="developer", project_id=self.p.pid)
        self.assertIn("DEPLOY.md", how["answer"])

    def test_FR_STA1_AC_15_missingfix_keeps_handoff_button_after_filing(self):
        src = (Path(HERE).parent / "cockpit" / "static" / "missingfix.js").read_text(encoding="utf-8")
        after_replace = src.split("fileBtn.replaceWith", 1)[1].split("} catch", 1)[0]
        self.assertNotIn("again()", after_replace)
        self.assertIn("new Map()", src)
