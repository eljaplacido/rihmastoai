"""One test-runner record per project (FR-TRN1, F4): read from every place a test command is said or found.

The fixture is an invented repository shaped like the ones people attach: a package whose tests import it from its
own folder (``agent``), so a run from the repository's root finds no test, and a CI workflow that runs them there,
with the folder set on the step. The console, the tests check, the assessment's runner and a mapping made with
map_runner each say a command in turn; the record names the newest person's word, says where every other place
stands, and the tests check runs what it names, in the folder it names.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_assess import run_cli  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assess_measure, assistant_ops, console, runner_ci, runner_record  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

UNIT = "python -m unittest discover -s tests"
WORKFLOW = """name: verify
on: [push, pull_request]
jobs:
  verify:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: web
    steps:
      - uses: actions/checkout@v4
      - name: install
        run: pip install -e .
      - name: tests
        working-directory: agent
        run: python -m unittest discover -s tests
"""
LINE = WORKFLOW.splitlines().index("        run: python -m unittest discover -s tests") + 1


def luru(dest: Path) -> Path:
    return git_repo(dest, {
        "README.md": "# Luru\n",
        ".github/workflows/verify.yml": WORKFLOW,
        "agent/luru/__init__.py": "",
        "agent/luru/core.py": "def two():\n    return 2\n",
        "agent/tests/__init__.py": "",
        "agent/tests/test_core.py": "import unittest\n\nfrom luru.core import two\n\n\nclass T(unittest.TestCase):\n"
                                    "    def test_two(self):\n        self.assertEqual(two(), 2)\n"})


class RecordTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = attached(self.factory, luru(self.tmp / "luru"), "Luru")

    def advance(self):
        self.clock.advance(minutes=1)

    def test_FR_TRN1_AC_1_one_record_from_every_place_and_the_newest_person_s_word_wins(self):
        found = runner_record.record(self.p)
        self.assertEqual((found["command"], found["cwd"], found["runs"], found["chosen"]), (UNIT, "agent", None, False))
        self.assertEqual(found["source"]["said"], f"stated in .github/workflows/verify.yml:{LINE}")
        self.assertIsNone(runner_record.chosen(self.p))
        self.assertEqual(runner_record.proposal(self.p),
                         {"command": UNIT, "roots": [{"cwd": "agent", "command": UNIT}], "runs": "here",
                          "note": f"stated in .github/workflows/verify.yml:{LINE}"})

        console.set_settings(self.p, person=PERSON, persona="developer", commands={"test": "python -m unittest"})
        rec = runner_record.record(self.p)
        self.assertEqual((rec["source"]["kind"], rec["runs"], rec["cwd"], rec["chosen"]), ("console", "here", "", True))
        self.assertEqual([o["kind"] for o in rec["others"]], ["ci"])
        self.assertTrue(rec["agree"], "one person's word agrees with itself")
        self.assertIn("stated in the console's settings", rec["words"])
        self.assertEqual(runner_record.proposal(self.p)["roots"][0]["cwd"], "agent", "the CI's folder is proposed")

        self.advance()
        kept = assess_measure.map_runner(self.p, command=UNIT, results=None, note="as verify.yml runs it",
                                         person=PERSON, persona="developer", cwd="./agent/", runs="here")
        self.assertEqual((kept["cwd"], kept["where"], kept["command"]), ("agent", "here", UNIT))
        rec = runner_record.record(self.p)
        self.assertEqual((rec["source"]["kind"], rec["cwd"], rec["runs"]), ("record", "agent", "here"))
        self.assertIn(f"mapped by {PERSON}", rec["source"]["said"])
        self.assertFalse(rec["agree"], "the console still says another command")
        self.assertIsNone(runner_record.proposal(self.p), "what runs now is what the CI states")
        self.assertEqual(self.p.read(assess_measure.RUNNER)["command"], UNIT, "the assessment's file, as before")
        logged = self.p.ledger().of_kind("assessment_runner_mapped")[-1]["event"]["payload"]
        self.assertEqual((logged["cwd"], logged["where"], logged["person"]), ("agent", "here", PERSON))

        self.advance()
        cstore.enable(self.p, "tests", person=PERSON, persona="developer", config={"command": "python -m unittest -v"})
        self.assertEqual(runner_record.record(self.p)["source"]["kind"], "check", "the newest word wins")
        self.advance()
        console.set_settings(self.p, person=PERSON, persona="developer", commands={"test": UNIT})
        self.assertEqual(runner_record.chosen(self.p)["kind"], "console")
        self.assertEqual(runner_record.chosen(self.p, runs="elsewhere"), None)

    def test_FR_TRN1_AC_1_a_home_made_before_the_record_reads_the_same_from_its_old_places(self):
        self.p.write(assess_measure.RUNNER, {"command": "make gates", "results": "build/gates.xml", "note": "",
                                             "person": "Ida Example", "persona": "it", "at": "2026-11-01T00:00:00Z"})
        rec = runner_record.record(self.p, look=False)
        self.assertEqual((rec["source"]["kind"], rec["command"], rec["results"], rec["runs"]),
                         ("assessment", "make gates", "build/gates.xml", "elsewhere"))
        self.assertIn("mapped for the assessment by Ida Example", rec["words"])
        self.assertEqual(assess_measure.runner(self.p)["command"], "make gates")
        self.assertFalse(self.p.path(runner_record.FILE).exists(), "reading migrates nothing on disk")
        self.p.write("inventory.json", {
            "stated_tests": {"used": None, "not_used": [{"command": "py -3 tools/gates.py test",
                                                         "where": "stated in AGENTS.md (line 7)",
                                                         "not_run": "py is not a test runner the kernel runs"}]},
            "tests": [{"runner": "pytest", "command": ["python", "-m", "pytest", "-q"], "basis": "conftest.py",
                       "cwd": "agent"}]})
        kinds = [p["kind"] for p in runner_record.places(self.p)]
        self.assertEqual(kinds, ["assessment", "ci", "instructions", "rule"])
        self.p.path(assess_measure.RUNNER).unlink()
        self.assertEqual(runner_record.record(self.p)["source"]["kind"], "ci", "the CI before the instructions")
        self.assertEqual(runner_record.record(self.p, look=False)["source"]["said"], "stated in AGENTS.md (line 7)")

    def test_FR_TRN1_AC_2_the_tests_check_runs_each_root_in_its_own_folder_and_a_bad_mapping_is_refused(self):
        cstore.enable(self.p, "tests", person=PERSON, persona="developer")
        before = cstore.run(self.p, "tests", person=PERSON, persona="developer")
        self.assertNotEqual(before["verdict"], "passed", before)
        self.assertEqual(runner_record.record(self.p)["last"]["from"], "the tests check")

        ledger = self.p.path("ledger.jsonl").read_text(encoding="utf-8")
        refused = [{"cwd": "../outside"}, {"roots": [{"cwd": "agent", "command": "x | y"}]}, {"runs": "sometimes"},
                   {"roots": "agent"}, {"cwd": "C:/elsewhere"}]
        for bad in refused:
            with self.assertRaises(assess_measure.RunnerRefused, msg=str(bad)):
                assess_measure.map_runner(self.p, command=UNIT, results=None, note=None, person=PERSON,
                                          persona="developer", **bad)
        with self.assertRaises(assess_measure.RunnerRefused):
            assess_measure.map_runner(self.p, command=UNIT, results=None, note=None, person="Bea End",
                                      persona="end_user", runs="here")
        self.assertEqual(self.p.path("ledger.jsonl").read_text(encoding="utf-8"), ledger, "nothing kept")

        assess_measure.map_runner(self.p, command=UNIT, results=None, note=None, person=PERSON, persona="developer",
                                  roots=[{"cwd": "agent"}], runs="here")
        after = cstore.run(self.p, "tests", person=PERSON, persona="developer")
        self.assertEqual(after["verdict"], "passed", after)
        self.assertIn("(in agent)", after["summary"])
        rec = runner_record.record(self.p)
        self.assertEqual((rec["last"]["verdict"], rec["last"]["from"]), ("passed", "the tests check"))

        assess_measure.map_runner(self.p, command=UNIT, results=None, note=None, person=PERSON, persona="developer",
                                  cwd="nowhere", runs="here")
        gone = cstore.run(self.p, "tests", person=PERSON, persona="developer")
        self.assertEqual(gone["verdict"], "not measured")
        self.assertIn("nowhere is not a folder", gone["summary"])

    def test_FR_TRN1_AC_3_ci_workflows_are_read_by_rule_with_the_folder_and_the_line(self):
        text = ("defaults:\n  run:\n    working-directory: ./web/\njobs:\n  a:\n    steps:\n"
                "      - uses: actions/checkout@v4\n        with:\n          args:\n            - pytest\n"
                "      - run: npm test   # the web's\n"
                "      - run: |\n          cd ../tools\n          python -m pytest -q\n"
                "          cd game && py -3 tools/hh.py test\n          echo ${{ matrix.x }} pytest\n"
                "  b:\n    steps:\n    - run: make test\n      working-directory: ${{ env.DIR }}\n"
                "    - run: cargo test --offline\n")
        self.assertEqual(runner_ci.steps(text), [
            {"command": "npm test", "cwd": "web", "line": 11},
            {"command": "python -m pytest -q", "cwd": "tools", "line": 14},
            {"command": "py -3 tools/hh.py test", "cwd": "tools/game", "line": 15},
            {"command": "cargo test --offline", "cwd": "web", "line": 21}])   # the workflow's own default
        self.assertIsNone(runner_ci.folder("../up"))
        self.assertEqual(runner_ci.folder("."), "")


class SurfacesTest(CockpitTestCase):
    def test_FR_TRN1_AC_4_the_cockpit_the_command_line_and_ask_rihma_read_and_map_the_same_record(self):
        p = attached(self.factory, luru(self.tmp / "luru"), "Luru")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/test-runner")
        self.assertEqual((status, got["record"]["cwd"], got["proposal"]["runs"]), (200, "agent", "here"))
        signer = {"person": PERSON, "persona": "developer"}
        path = f"/api/projects/{p.pid}/assessment/runner"
        self.assertEqual(self.call("POST", path, {"command": UNIT, "cwd": "../x", **signer})[0], 400)
        self.assertEqual(self.call("POST", path, {"command": UNIT, "runs": "here", "person": "Bea End",
                                                  "persona": "end_user"})[0], 403)
        status, got, _ = self.call("POST", path, {"command": UNIT, "roots": [{"cwd": "agent"}], "runs": "here",
                                                  **signer})
        self.assertEqual((status, got["record"]["source"]["kind"], got["record"]["cwd"]), (200, "record", "agent"))
        self.assertIn("tests check", got["next"])
        code, out, err = run_cli("--home", str(self.factory.home), "assessment", "test-runner", p.pid)
        self.assertEqual((code, out["record"]["runs"], out["proposal"]), (0, "here", None), err)
        code, out, err = run_cli("--home", str(self.factory.home), "assessment", "runner", p.pid, "--command", UNIT,
                                 "--cwd", "agent", "--runs", "elsewhere", "--person", PERSON, "--persona", "it")
        self.assertEqual((code, out["runner"]["where"]), (0, "elsewhere"), err)
        sent = assistant_ops.OPS["map_runner"][4]
        self.assertTrue({"roots", "cwd", "runs"} <= set(sent), "Ask Rihma's map_runner takes the same")
        proposal = runner_record.proposal(p) or {"command": UNIT, "roots": [{"cwd": "agent", "command": UNIT}],
                                                 "runs": "here"}
        offered = assistant_ops.proposal(self.factory, "map_runner", proposal, persona="developer", project=p)
        self.assertEqual(offered["args"]["call"]["body"]["roots"], [{"cwd": "agent", "command": UNIT}])


if __name__ == "__main__":
    unittest.main()
