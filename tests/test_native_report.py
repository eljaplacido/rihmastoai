"""Two more of a project's own sources (FR-SRP1): a markdown report's verdict table read as test results, and a
JSON task list read as tasks with what each depends on; both detected by rule, mapped signed and read with path and
line. A markdown task list is read as before."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import native_fixture as fx  # noqa: E402
from alignment_fixture import git, write  # noqa: E402
from factory_fakes import FixedClock  # noqa: E402

from kernel import native_apply, native_chat, native_readers, native_report, native_sources  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.store import Factory  # noqa: E402

WHO = {"person": "Aino Example", "persona": "developer"}
REPORT = """# Verification report

Some words before the table.

## Gates

| Check | Owner | Verdict |
|-------|-------|---------|
| Scores never go below zero | dev | PASS |
| Ties go to the earlier player | dev | **FAIL** |
| The board refuses a ninth piece | dev | ✅ |
| Help text reads well | dev | not run |

## Notes

| Item | Note |
|------|------|
| nothing | here |
"""
TASKS = json.dumps({"tasks": [
    {"id": "T-1", "title": "Floor the score", "status": "done", "files": ["engine/core_1.py"]},
    {"id": "T-2", "title": "Give ties to the earlier player", "status": "in progress", "depends_on": ["T-1"],
     "acceptance": ["equal scores: the first to reach it wins"]},
    {"id": "T-3", "title": "Refuse a ninth piece", "status": "todo", "depends_on": ["T-1", "T-2"],
     "requirements": ["RULE-004"]},
]}, indent=2) + "\n"


class ReadersTest(unittest.TestCase):
    def test_FR_SRP1_AC_1_a_reports_verdict_table_is_read_as_results(self) -> None:
        got = native_report.report_table(REPORT, "reports/verify-report.md")
        self.assertEqual(got["format"], "report_table")
        self.assertEqual(got["counts"], {"passed": 2, "failed": 1, "skipped": 1, "not said": 0})
        first = got["cases"][0]
        self.assertEqual((first["name"], first["suite"], first["status"], first["line"]),
                         ("Scores never go below zero", "Gates", "passed", 9))
        with self.assertRaises(native_readers.SourceUnreadable) as e:
            native_report.report_table("| Item | Note |\n|---|---|\n| a | b |\n", "notes-report.md")
        self.assertIn("verdict column", str(e.exception))

    def test_FR_SRP1_AC_2_a_json_task_list_is_read_with_what_each_depends_on(self) -> None:
        tasks = native_report.task_records(TASKS, "plan/tasks.json")
        self.assertEqual([t["ref"] for t in tasks], ["T-1", "T-2", "T-3"])
        self.assertEqual(tasks[2]["depends_on"], ["T-1", "T-2"])
        self.assertEqual(tasks[1]["criteria"], ["equal scores: the first to reach it wins"])
        self.assertEqual(tasks[2]["requirements"], ["RULE-004"])
        self.assertEqual(tasks[0]["files"], ["engine/core_1.py"])
        self.assertTrue(tasks[0]["done"])
        self.assertFalse(tasks[1]["done"])
        self.assertTrue(all(t["path"] == "plan/tasks.json" and t["line"] > 1 for t in tasks))
        self.assertEqual(native_report.adapter_for("results", "reports/*.md"), "report_table")
        self.assertEqual(native_report.adapter_for("tasks", "plan/tasks.json"), "records")
        self.assertIsNone(native_report.adapter_for("tasks", "rounds/*/README.md"))


class DetectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-srp-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = fx.make_repo(self.tmp / "repo")
        write(self.repo, {"reports/verify-report.md": REPORT, "plan/tasks.json": TASKS})
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "A report and a task list", when="2026-03-20T10:00:00+00:00")
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        self.p = attach(self.factory, "Board engine", repo=self.repo, **WHO)

    def test_FR_SRP1_AC_3_detection_proposes_the_report_and_the_task_list(self) -> None:
        found = {(d["kind"], d.get("adapter")): d for d in native_apply.view(self.p)["detected"]}
        self.assertEqual(found[("results", "report_table")]["glob"], "reports/verify-report.md")
        self.assertEqual(found[("tasks", "records")]["glob"], "plan/tasks.json")
        self.assertIn("verdict table of 4 row(s)", found[("results", "report_table")]["why"])
        self.assertIn(("tasks", "markdown"), {(k, a or "markdown") for k, a in found}, "markdown tasks still found")
        self.assertNotIn("plan/tasks.json", [r["glob"] for r in native_apply.view(self.p)["detected"]
                                             if r["kind"] == "requirements"])

    def test_FR_SRP1_AC_4_mapped_they_are_read_with_path_and_line(self) -> None:
        for d in native_apply.view(self.p)["detected"]:
            if d.get("adapter") in ("report_table", "records") and d["kind"] in ("results", "tasks"):
                native_sources.map_source(self.p, key=d["key"], **WHO)
        got = native_sources.latest_read(self.p)
        report = next(r for r in got["results"] if r["path"] == "reports/verify-report.md")
        self.assertEqual(report["format"], "report_table")
        self.assertEqual(report["counts"]["failed"], 1)
        listed = [t for t in got["tasks"] if t["path"] == "plan/tasks.json"]
        self.assertEqual([t["title"] for t in listed], ["Floor the score", "Give ties to the earlier player",
                                                        "Refuse a ninth piece"])
        self.assertEqual(listed[2]["depends_on"], ["T-1", "T-2"])
        spec = native_sources.map_source(self.p, spec={"kind": "results", "glob": "reports/*.md"}, **WHO)["source"]
        self.assertEqual(spec["adapter"], "report_table", "a markdown glob given in words reads as a report")

    def test_FR_SRP1_AC_5_ask_rihma_maps_a_report_as_results(self) -> None:
        for words in ("use reports/verify-report.md as test reports", "read reports/verify-report.md as verdicts"):
            out = native_chat.answer(self.factory, words, self.p, "developer")
            act = next(p for p in out["propose"] if p["action"] == "act")
            self.assertEqual(act["args"]["op"], "map_source", words)
            self.assertEqual(act["args"]["key"], "results:reports/verify-report.md", words)
            self.assertIn("verdict table of 4 row(s)", out["answer"])
        made = native_sources.map_source(self.p, key=act["args"]["key"], **WHO)["source"]
        self.assertEqual((made["kind"], made["adapter"]), ("results", "report_table"))


if __name__ == "__main__":
    unittest.main()
