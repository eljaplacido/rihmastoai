"""The one test-runner record in the cockpit and in Ask Rihma (FR-TRN1-AC-5).

Over tests/test_runner_record.py's invented repository (a package whose tests run from its own folder, ``agent``,
as its CI workflow states): Ask Rihma answers "where do my tests run?" from the same record the Assessment view's
tests card reads, with the source of truth, the other places agreeing or differing and the last result, and proposes
what the CI states as map_runner; "run the tests in agent/" proposes that folder as the root. "Use the project's own
test runner" stays Health's fix. The cockpit maps roots, a folder and where it runs, signed, through the same route
(a bad folder a 400, a persona that maps no runner a 403), and the record it answers with is the one Ask Rihma reads.
The browser drive is tests/test_ui_test_runner.py.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON, attached  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_runner_record import LINE, UNIT, luru  # noqa: E402

from kernel import assess_measure, assistant, parity, runner_chat, runner_record  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAID = f"stated in .github/workflows/verify.yml:{LINE}"


def acts(out: dict) -> list[dict]:
    return [p for p in out.get("propose") or [] if p.get("action") == "act"]


class ChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = attached(self.factory, luru(self.tmp / "luru"), "Luru")

    def ask(self, question: str, persona: str = "developer") -> dict:
        return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid, person=PERSON)

    def test_FR_TRN1_AC_5_where_do_my_tests_run_is_answered_from_the_record_with_the_cis_proposal(self):
        out = self.ask("Where do my tests run?")
        self.assertEqual(out["matches"], ["test_runner_record"], out)
        self.assertIn(f"`{UNIT}` in agent", out["answer"])
        self.assertIn(SAID, out["answer"])
        self.assertIn("Last result: not measured yet", out["answer"])
        self.assertIn("confirm below to use it", out["answer"])
        self.assertIn("Rihmasto does not run it here yet", out["answer"], "nobody mapped a runner: nothing runs")
        self.assertNotIn("something else", out["answer"])
        made = acts(out)
        self.assertEqual(len(made), 1, out)
        body = made[0]["args"]["call"]["body"]
        self.assertEqual((body["roots"], body["runs"]), ([{"cwd": "agent", "command": UNIT}], "here"))
        self.assertEqual(made[0]["args"]["call"]["path"], f"/api/projects/{self.p.pid}/assessment/runner")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/assessment", "control": "assessment_runner_map"})
        for q in ("Which test command does Rihmasto use?", "Do the test commands agree?"):
            self.assertEqual(self.ask(q)["matches"], ["test_runner_record"], q)

    def test_FR_TRN1_AC_5_after_a_person_maps_it_the_answer_names_them_and_the_places_that_differ(self):
        assess_measure.map_runner(self.p, command=UNIT, results=None, note=None, person=PERSON, persona="developer",
                                  roots=[{"cwd": "agent"}], runs="here")
        self.clock.advance(minutes=1)
        from kernel import console

        console.set_settings(self.p, person=PERSON, persona="developer", commands={"test": "python -m unittest"})
        out = self.ask("where do the tests run?")
        self.assertIn("Source of truth: stated in the console's settings", out["answer"])
        self.assertIn(f"mapped by {PERSON}: `{UNIT}` in agent, differs", out["answer"])
        self.assertIn("places people said disagree", out["answer"])
        self.assertEqual(out["navigate"]["control"], "assessment_runner_map")
        self.assertTrue(acts(out), "the CI's proposal is offered again: Rihmasto now runs the console's")

    def test_FR_TRN1_AC_5_use_the_cis_command_and_run_tests_in_a_folder_propose_map_runner(self):
        out = self.ask("Use the CI's test command")
        body = acts(out)[0]["args"]["call"]["body"]
        self.assertEqual(body, {"command": UNIT, "roots": [{"cwd": "agent", "command": UNIT}], "runs": "here",
                                "note": SAID})
        out = self.ask("run `python -m pytest -q` in agent/")
        body = acts(out)[0]["args"]["call"]["body"]
        self.assertEqual((body["roots"], body["runs"]), ([{"cwd": "agent", "command": "python -m pytest -q"}], "here"))
        out = self.ask("run the tests in the agent folder")
        self.assertEqual(acts(out)[0]["args"]["call"]["body"]["roots"][0], {"cwd": "agent", "command": UNIT},
                         "the record's command, from its CI")
        refused = self.ask("run the tests in ../elsewhere/")
        self.assertEqual(acts(refused), [])
        self.assertIn("is not a folder inside the repository", refused["answer"])

    def test_FR_TRN1_AC_5_a_persona_that_maps_no_runner_is_told_whose_it_is(self):
        out = self.ask("use the CI's test command", persona="end_user")
        self.assertEqual(acts(out), [])
        self.assertIn("A runner is mapped by a developer, it, operations, product owner", out["answer"])

    def test_FR_TRN1_AC_5_the_projects_own_test_runner_stays_healths_fix(self):
        self.assertIsNone(runner_chat.answer(self.factory, "use the project's own test runner", self.p, "developer"))
        out = self.ask("use the project's own test runner")
        self.assertNotEqual(out.get("matches"), ["test_runner_record"], out)
        self.assertIsNone(runner_chat.answer(self.factory, "run the tests in Luru", self.p, "developer"),
                          "a project's title is not a folder")
        self.assertIsNone(runner_chat.answer(self.factory, "where do my tests run?", None, "developer"))


class SurfaceTest(CockpitTestCase):
    def test_FR_TRN1_AC_5_the_cockpit_maps_roots_signed_and_ask_rihma_reads_the_same_record(self):
        p = attached(self.factory, luru(self.tmp / "luru"), "Luru")
        signer = {"person": PERSON, "persona": "developer"}
        path = f"/api/projects/{p.pid}/assessment/runner"
        roots = [{"cwd": "agent", "command": UNIT}, {"cwd": "web", "command": "python -m unittest"}]
        self.assertEqual(self.call("POST", path, {"command": UNIT, "roots": [{"cwd": "/abs"}], **signer})[0], 400)
        self.assertEqual(self.call("POST", path, {"command": UNIT, "roots": roots, "runs": "here", "person": "Bea End",
                                                  "persona": "end_user"})[0], 403)
        status, got, _ = self.call("POST", path, {"command": UNIT, "roots": roots, "cwd": "agent", "runs": "here",
                                                  "results": "", "note": "two packages", **signer})
        self.assertEqual(status, 200, got)
        self.assertEqual([r["cwd"] for r in got["record"]["roots"]], ["agent", "web"])
        status, read, _ = self.call("GET", f"/api/projects/{p.pid}/test-runner")
        self.assertEqual((status, read["record"]["roots"], read["record"]["runs"]), (200, got["record"]["roots"], "here"))
        self.assertEqual(read["record"]["source"]["kind"], "record")
        self.assertIsNotNone(read["proposal"], "its CI states one folder, Rihmasto runs two")
        said = runner_chat.record_answer(self.factory, p, "developer")["answer"]
        self.assertIn(f"`{UNIT}` in agent (and 1 more folders)", said)
        self.assertIn(f"mapped by {PERSON} (two packages)", said)
        self.assertIn(f"Rihmasto runs `{UNIT}` in agent instead", said)
        self.assertEqual(runner_record.record(p)["roots"], read["record"]["roots"])

    def test_FR_TRN1_AC_5_the_tests_card_reads_and_maps_the_record_and_both_halves_are_on_the_map(self):
        js = (ROOT / "cockpit" / "static" / "testrunner.js").read_text(encoding="utf-8")
        for needed in ('"data-control": "test_runner_record"', "/test-runner", '"data-control": "assessment_runner_map"',
                       "roots", "runs", "e.status === 400", "e.status === 403", "MAX_ROOTS = 20", "trn-use-ci"):
            self.assertIn(needed, js)
        card = (ROOT / "cockpit" / "static" / "assessment_precise.js").read_text(encoding="utf-8")
        self.assertIn("runnerRecordCard(pid, a, kit)", card)
        self.assertNotIn("runnerForm(", card)
        controls = {c["id"]: c for c in ui_map()["controls"]}
        self.assertIn("test_runner_record", controls)
        self.assertIn("tests card", controls["assessment_runner_map"]["where"])
        self.assertIn("test_runner_record", parity.READS)
        self.assertEqual(parity.CHAT["assessment_runner_map"], ("op", "map_runner"))


if __name__ == "__main__":
    unittest.main()
