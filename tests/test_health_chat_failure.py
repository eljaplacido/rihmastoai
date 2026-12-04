"""A failure question that names no check is answered from what fails, with only that failure's own fix proposed
(FR-ASK1, SW-status-5 and SW-ask-3): never an unrelated setup gap's fix, never a fix for a check not listed.

The fixtures are generic: a project made in a temporary home, Health's rows and fixes stated by hand.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_ask_state import AskCase  # noqa: E402

UNNAMED = ("why is it failing?", "what went wrong?", "why does it fail?", "why is the project failing?",
           "mikä meni vikaan")


def acts(out):
    return [p for p in out["propose"] if p["action"] != "open"]


def gap(check):
    return {"check": check, "kind": check, "state": "gap",
            "cause": {"title": "A check its kind should have is off", "realness_said": "setup gap",
                      "means": "It is not enabled.", "fix": "Enable it"}}


class UnnamedFailureTest(AskCase):
    def fix(self, p, fid, check):
        return SimpleNamespace(id=fid, title=f"Fix {check}", projects=[p.pid], op="run_check",
                               args_for=lambda pid, c=check: {"check": c})

    def ask_causes(self, p, rows, fixes, question):
        from kernel import health_chat

        with mock.patch("kernel.health_causes.project_rows", return_value=rows), \
                mock.patch("kernel.health_fixes.provide", return_value=fixes):
            return health_chat._project_causes(self.factory, p, "developer", question)

    def test_FR_ASK1_AC_38_an_unnamed_failure_question_proposes_only_the_failing_checks_own_fix(self):
        p = self.new(title="Desk")
        rows = [gap("tests"),
                {"check": "secrets", "kind": "secrets", "state": "failing",
                 "cause": {"title": "Values to look at", "realness_said": "real failure", "means": "", "fix": "Look"}}]
        fixes = [self.fix(p, "health.enable.dependencies", "dependencies"), self.fix(p, "health.enable.tests", "tests"),
                 self.fix(p, "health.secrets.rejudge", "secrets")]
        for q in UNNAMED:
            out = self.ask_causes(p, rows, fixes, q)
            self.assertEqual([x["args"]["fixes"] for x in acts(out)], [["health.secrets.rejudge"]], q)
            self.assertIn("Next step: confirm \"Fix secrets\"", out["answer"], q)
            self.assertTrue(out["answer"].split("\n")[1].startswith("- secrets:"), "the failure leads: " + q)
            self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/checks?explain=secrets", q)

    def test_FR_ASK1_AC_3_a_failing_check_with_no_fix_of_its_own_is_explained_never_an_unrelated_gap_fixed(self):
        p = self.new(title="Shop")
        rows = [gap("dependencies"), gap("tests"),
                {"check": "ci", "kind": "ci", "state": "failing",
                 "cause": {"title": "The automatic checks on GitHub are failing", "realness_said": "real failure",
                           "means": "The latest run failed.", "fix": "Open the failing run on GitHub."}}]
        fixes = [self.fix(p, "health.enable.dependencies", "dependencies"), self.fix(p, "health.enable.tests", "tests")]
        for q in UNNAMED:
            out = self.ask_causes(p, rows, fixes, q)
            self.assertEqual(acts(out), [], "no setup gap's fix is proposed for a failure: " + q)
            self.assertIn("Next step: open ci's Explain on Health", out["answer"], q)
            self.assertIn("open the failing run on GitHub", out["answer"].split("Next step:")[1], q)
            self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/checks?explain=ci", q)
            self.assertEqual([x["action"] for x in out["propose"]], ["open"], q)

    def test_FR_ASK1_AC_3_a_named_check_still_leads_and_gets_its_own_fix(self):
        p = self.new(title="Desk")
        rows = [{"check": "ci", "kind": "ci", "state": "failing", "cause": {"title": "CI fails", "fix": "Open it"}},
                gap("tests")]
        fixes = [self.fix(p, "health.enable.tests", "tests")]
        out = self.ask_causes(p, rows, fixes, "why are the tests failing?")
        self.assertEqual([x["args"]["fixes"] for x in acts(out)], [["health.enable.tests"]])
        self.assertTrue(out["answer"].split("\n")[1].startswith("- tests:"), out["answer"])


if __name__ == "__main__":
    unittest.main()
