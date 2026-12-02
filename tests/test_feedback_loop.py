"""The feedback loop you can see (FR-FBL1): reported, taken, fixed in a commit, live here, said back."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import feedback_loop, feedback_loop_chat  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402


def head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


class LoopTest(FactoryTestCase):
    def test_FR_FBL1_AC_1_a_report_is_taken_fixed_in_a_commit_and_said_to_be_live_here(self):
        item = feedback_loop.report(self.factory, words="The map shows nothing under Needs attention",
                                    person="Aino", persona="business_owner", source="chat")
        self.assertEqual((item["id"], item["state"]), ("FB-0001", "received"))
        feedback_loop.update(self.factory, item["id"], state="being fixed", by="claude-code for Aino")
        here = head()                                        # empty outside a git checkout (an exported tree)
        commit = here or "0123456789abcdef0123456789abcdef01234567"
        done = feedback_loop.update(self.factory, item["id"], state="fixed", by="claude-code for Aino", commit=commit,
                                    summary="the attention list ignores the lens")
        self.assertEqual(done["state"], "fixed")
        if here:                                             # a git checkout: its own HEAD runs here
            self.assertTrue(done["live"])
        line = feedback_loop.said(feedback_loop.items(self.factory)[0])
        self.assertIn("the attention list ignores the lens", line)
        self.assertEqual([h["state"] for h in feedback_loop.items(self.factory)[0]["history"]],
                         ["received", "being fixed", "fixed"])
        kinds = [r["event"]["kind"] for r in self.factory.project("_factory").ledger().records()]
        self.assertEqual((kinds.count("feedback_reported"), kinds.count("feedback_state")), (1, 2))

    def test_FR_FBL1_AC_2_a_fix_names_its_commit_and_only_a_person_says_wont_fix_with_why(self):
        item = feedback_loop.report(self.factory, words="Health says nothing useful", person="Aino",
                                    persona="business_owner")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.update(self.factory, item["id"], state="fixed", by="claude-code")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.update(self.factory, item["id"], state="won't fix", by="claude-code", note="no")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.report(self.factory, words="x" * 10, person="factory", persona="business_owner")
        out = feedback_loop.update(self.factory, item["id"], state="won't fix", by="Aino", persona="business_owner",
                                   note="covered by FB-0002")
        self.assertEqual(out["state"], "won't fix")

    def test_FR_FBL1_AC_3_ask_rihma_records_feedback_on_confirmation_and_says_where_each_stands(self):
        got = feedback_loop_chat.answer(self.factory, "feedback: the Square asks me to add signals by hand", None,
                                        "business_owner")
        self.assertEqual(got["propose"][0]["args"]["op"], "report_feedback")
        self.assertIn("Square", got["propose"][0]["args"]["words"])
        feedback_loop.report(self.factory, words="Health lists failures without meaning", person="Aino",
                             persona="business_owner")
        status = feedback_loop_chat.answer(self.factory, "what happened to my feedback?", None, "business_owner")
        self.assertIn("FB-0001", status["answer"])
        self.assertIn("1 received", status["answer"])
        self.assertIsNone(feedback_loop_chat.answer(self.factory, "how do I pause the project?", None, "developer"))


if __name__ == "__main__":
    unittest.main()
