"""FR-ITO1 with FR-SET1 (M-092): a described automation that names an eval set, every eval set or the IT check set is
the run_assessment of that target, checked as kernel/automations.py checks it, and never one of Gnomon's audits."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import automation_compose as compose  # noqa: E402


class EvalSetWordsTest(FactoryTestCase):
    def test_FR_ITO1_AC_3_a_described_eval_set_or_check_set_is_an_assessment_of_that_target(self):
        p = self.new(title="Loans")
        for words, target in (("every monday run the eval set spec_testability", "evalset:role:spec_testability"),
                              ("every monday run the role eval set ask_answers", "evalset:role:ask_answers"),
                              ("every monday run the role eval set goal plans", "evalset:role:goal_plans"),
                              ("weekly run the eval sets", "evalsets"),
                              ("every friday run all eval sets", "evalsets"),
                              ("joka maanantai aja arviointijoukot", "evalsets"),
                              ("every sunday run the infra check set", "infra")):
            out = compose.compose(self.factory, words, project=p)
            self.assertEqual(out["draft"]["action"], {"kind": "run_assessment", "target": target}, words)
            checked, why = compose.check(self.factory, out["draft"])
            self.assertIsNone(why, words)
            self.assertEqual(checked["action"], {"kind": "run_assessment", "target": target}, words)
            self.assertTrue(out["ok"], (words, out))
        # an eval set by a name that is none of them is not read as a Gnomon audit
        out = compose.compose(self.factory, "every monday run the eval set nonsense", project=p)
        self.assertFalse(out["ok"])
        self.assertIsNone(out["draft"].get("action"))
        # the others keep their own readings
        self.assertEqual(compose.compose(self.factory, "every monday re-read the repository",
                                         project=p)["draft"]["action"]["kind"], "align_scan")
        self.assertEqual(compose.compose(self.factory, "every night run the security posture audit",
                                         project=p)["draft"]["action"], {"kind": "run_eval", "eval": "security"})

    def test_FR_ITO1_AC_3_eval_set_words_without_a_run_verb_keep_their_own_action(self):
        """Only a run verb that governs the set words makes an assessment of them; "gnomon" names Gnomon's evals."""
        p = self.new(title="Loans")
        for words, kind in (("when the eval sets fail, open a change proposal", "change"),
                            ("every monday summarize the eval sets results", "ask"),
                            ("every day probe production and if the infra checks fail tell teams", "probe")):
            out = compose.compose(self.factory, words, project=p)
            self.assertEqual((out["draft"].get("action") or {}).get("kind"), kind, words)
        out = compose.compose(self.factory, "every monday run the gnomon eval set security", project=p)
        self.assertEqual(out["draft"]["action"], {"kind": "run_eval", "eval": "security"})


if __name__ == "__main__":
    unittest.main()
