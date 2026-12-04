"""The results report (FR-RES1): built from a run's real outputs for one revision, a part with no output said as not
run (never passed, never 0), the browser tests and the screenshots indexed per view, persona, theme and width, and no
path or name of the machine it was built on in what it writes. Offline: a fake run folder and a fake checkout."""

import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(Path(__file__).parent))

import results_report  # noqa: E402
from test_docs import HOME_PATH, PRIVATE_ADDRESS, WINDOWS_USER_PATH  # noqa: E402

SHA = "0123456789abcdef0123456789abcdef01234567"
SUITE = """...F..s
======================================================================
FAIL: test_FR_X_AC_1_it_works (tests.test_alpha.AlphaTest.test_FR_X_AC_1_it_works)
----------------------------------------------------------------------
Ran 7 tests in 1.2s

FAILED (failures=1, skipped=1)
Ran 5 tests in 0.4s

OK (skipped=2)
"""
BROWSER = """test_drive (tests.test_ui_a.ATest.test_drive) ... ok
test_other (tests.test_ui_b.BTest.test_other)
A docstring's first line ... FAIL
"""
SKIPPED_ONLY = """test_drive (tests.test_ui_a.ATest.test_drive) ... skipped 'Chrome is not installed'
test_other (tests.test_ui_b.BTest.test_other) ... skipped 'Chrome is not installed'
"""
ACCEPTANCE = """# The acceptance matrix

| Cell | Setting | Persona actions | What must happen | Proof | State |
|---|---|---|---|---|---|
| `G1.demo` | mixed | Aino | it runs | `test_x` | **passes** |
| `G1.pilot` | mixed | Aino | it runs | `test_y` | **pending** |
| `B.demo` | mixed | Aino | it runs | live L1 | **passes** |
"""


class ReportCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-results-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root, self.run = self.tmp / "checkout", self.tmp / "run"
        tests = self.root / "tests"
        (tests / "acceptance").mkdir(parents=True)
        self.run.mkdir()
        (tests / "test_ui_drive.py").write_text("import json\n", encoding="utf-8")
        (tests / "test_ui_a.py").write_text("from test_ui_drive import Browser\n", encoding="utf-8")
        (tests / "test_ui_b.py").write_text("import test_ui_a\n", encoding="utf-8")       # drives it through ui_a
        (tests / "test_ui_c.py").write_text("from test_ui_drive import Browser\n", encoding="utf-8")
        (tests / "test_alpha.py").write_text("import unittest\n", encoding="utf-8")
        (tests / "acceptance" / "test_greenfield.py").write_text("", encoding="utf-8")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "acceptance.md").write_text(ACCEPTANCE, encoding="utf-8")
        results = self.root / "docs" / "results"
        results.mkdir()
        (results / "README.md").write_text("# Results\n\nLatest: not run yet.\n", encoding="utf-8")
        self.shots = self.root / "docs" / "screenshots" / SHA[:8]
        self.shots.mkdir(parents=True)
        for name in ("board--developer--dark--1440.png", "home--business_owner--light--390.png", "odd.png"):
            (self.shots / name).write_bytes(b"\x89PNG\r\n")

    def full_run(self):
        (self.run / "suite.txt").write_text(SUITE, encoding="utf-8")
        (self.run / "browser.txt").write_text(BROWSER, encoding="utf-8")
        (self.run / "contract_check.txt").write_text("PASSED  2 requirements, 3 criteria, 1 tasks, 0 violations\n",
                                                     encoding="utf-8")
        (self.run / "contract_trace.json").write_text(json.dumps({"verdict": "passed", "summary": {
            "criteria": 3, "named": 3, "not_measured": 0}}), encoding="utf-8")

    def gather(self):
        return results_report.gather(self.root, self.run, rev=SHA, date="2026-12-02")


class ResultsReportTest(ReportCase):
    def test_FR_RES1_AC_1_the_report_is_built_from_the_runs_real_outputs(self):
        self.full_run()
        r = self.gather()
        self.assertEqual((r["revision"], r["short"]), (SHA, SHA[:8]))
        s = r["suite"]
        self.assertEqual((s["state"], s["ran"], s["failures"], s["errors"], s["skipped"]), ("failed", 12, 1, 0, 3))
        self.assertEqual(s["failed"], ["tests.test_alpha.AlphaTest.test_FR_X_AC_1_it_works"])
        self.assertEqual(r["contract"]["check"]["state"], "passed")
        self.assertEqual(r["contract"]["trace"], {"state": "passed", "criteria": 3, "named": 3, "not_measured": 0})
        self.assertEqual(r["acceptance"]["by_state"], {"passes": 2, "pending": 1})
        self.assertEqual(r["acceptance"]["tests"], ["test_greenfield"])
        made = results_report.write(r, self.root / "docs" / "results")
        self.assertEqual([p.name for p in made], [f"2026-12-02-{SHA[:8]}.md", f"2026-12-02-{SHA[:8]}.html"])
        md = made[0].read_text(encoding="utf-8")
        self.assertIn("| Test suite | failed | 12 ran, 1 failures, 0 errors, 3 skipped |", md)
        page = made[1].read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<!DOCTYPE html>") and "<table>" in page)
        self.assertNotRegex(page, r"<(?:script|link|img)\b|https?://")            # self-contained
        index = (self.root / "docs" / "results" / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"Latest: [2026-12-02-{SHA[:8]}](2026-12-02-{SHA[:8]}.md)", index)

    def test_FR_RES1_AC_2_a_part_with_no_output_is_not_run_never_passed_or_0(self):
        r = self.gather()                                                         # an empty run folder
        self.assertEqual(r["suite"], {"state": "not run"})
        self.assertEqual(r["gate"], {"state": "not run"})
        self.assertEqual(r["contract"], {"check": {"state": "not run"}, "trace": {"state": "not run"}})
        self.assertEqual({b["state"] for b in r["browser"]}, {"not run"})
        md = results_report.markdown(r)
        for row in ("| Test suite | not run | not run |", "| Quality gate | not run |",
                    "| Contract check | not run | not run |", "| Contract trace | not run | not run |",
                    "| Browser tests | not run | 4 not run of 4 modules |"):
            self.assertIn(row, md)
        self.assertNotIn("passed", md)
        self.assertNotRegex(md, r"\| Test suite \| [^|]*\| 0 ")

    def test_FR_RES1_AC_2_a_gate_or_check_with_no_verdict_is_failed_and_an_empty_suite_is_not_a_pass(self):
        (self.run / "gate.txt").write_text("Traceback: it stopped\n", encoding="utf-8")
        (self.run / "contract_check.txt").write_text("", encoding="utf-8")
        (self.run / "suite.txt").write_text("Ran 0 tests in 0.0s\n\nOK\n", encoding="utf-8")
        r = self.gather()
        self.assertEqual(r["gate"]["state"], "failed")
        self.assertEqual(r["contract"]["check"]["state"], "failed")
        self.assertEqual(r["suite"]["state"], "failed")
        (self.run / "gate.txt").write_text("...\nGATE PASSED\n", encoding="utf-8")
        self.assertEqual(self.gather()["gate"], {"state": "passed"})

    def test_FR_RES1_AC_2_browser_modules_that_only_skipped_did_not_run_a_browser(self):
        (self.run / "browser.txt").write_text(SKIPPED_ONLY, encoding="utf-8")       # no Chrome: every test skipped
        r = self.gather()
        self.assertEqual({b["module"]: b["state"] for b in r["browser"]},
                         {"test_ui_a": "skipped", "test_ui_b": "skipped", "test_ui_c": "not run",
                          "test_ui_drive": "not run"})
        md = results_report.markdown(r)
        self.assertIn("| Browser tests | not run | 2 skipped, 2 not run of 4 modules |", md)
        self.assertNotRegex(md, r"\| Browser tests \| (?:run|passed) ")

    def test_browser_row_counts_passed_failed_skipped_and_not_run(self):
        self.full_run()
        md = results_report.markdown(self.gather())
        self.assertIn("| Browser tests | failed | 1 passed, 1 failed, 2 not run of 4 modules |", md)
        (self.run / "browser.txt").write_text(BROWSER.split("test_other")[0], encoding="utf-8")
        md = results_report.markdown(self.gather())
        self.assertIn("| Browser tests | passed | 1 passed, 3 not run of 4 modules |", md)

    def test_FR_RES1_AC_3_browser_tests_and_screenshots_are_indexed_per_view_persona_theme_and_width(self):
        self.full_run()
        r = self.gather()
        self.assertEqual({b["module"]: b["state"] for b in r["browser"]},
                         {"test_ui_a": "passed", "test_ui_b": "failed", "test_ui_c": "not run",
                          "test_ui_drive": "not run"})
        shots = r["screenshots"]
        self.assertEqual(shots["state"], "taken")
        rows = {s["file"]: (s["view"], s["persona"], s["theme"], s["width"]) for s in shots["shots"]}
        base = f"docs/screenshots/{SHA[:8]}/"
        self.assertEqual(rows[base + "board--developer--dark--1440.png"], ("board", "developer", "dark", "1440"))
        self.assertEqual(rows[base + "home--business_owner--light--390.png"], ("home", "business_owner", "light", "390"))
        self.assertEqual(rows[base + "odd.png"][0], "unnamed")
        md = results_report.markdown(r)
        self.assertIn("| board | developer | dark | 1440 |", md)
        self.assertIn("| `test_ui_c` | not run |", md)

    def test_nothing_written_names_the_machine_it_was_built_on(self):
        self.full_run()
        made = results_report.write(self.gather(), self.root / "docs" / "results")
        for path in made:
            body = path.read_text(encoding="utf-8")
            self.assertNotIn(str(self.tmp), body)
            self.assertNotIn(self.tmp.as_posix(), body)
            for shape in (WINDOWS_USER_PATH, HOME_PATH, PRIVATE_ADDRESS):
                self.assertIsNone(shape.search(body), path.name)

    def test_the_command_line_builds_the_report_and_the_readme_and_docs_index_link_the_results(self):
        self.full_run()
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = results_report.main(["build", "--run", str(self.run), "--rev", SHA], root=self.root)
        self.assertEqual(code, 0)
        self.assertRegex(out.getvalue(), rf"wrote \d{{4}}-\d{{2}}-\d{{2}}-{SHA[:8]}\.md")
        self.assertIn("](docs/results/README.md)", (REPO / "README.md").read_text(encoding="utf-8"))
        self.assertIn("](results/README.md)", (REPO / "docs" / "README.md").read_text(encoding="utf-8"))
        self.assertTrue(re.search(r"(?m)^Latest: ", (REPO / "docs" / "results" / "README.md").read_text(
            encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
