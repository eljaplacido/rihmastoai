"""The rule answers for a change's reach (FR-TM3-AC-10), a failing model endpoint (FR-MDL1-AC-12) and what the code
connects to (FR-ITD1-AC-9) take only their own questions: the questions other answerers had before keep their
answers (a run of the IT checks, a requirement not declared, a plan for the model routing, a failed cell)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import integration_detect_chat, model_fix_chat, scope_reach_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class PlatformAskRoutesTest(FactoryTestCase):
    def matches(self, question: str, persona: str = "developer") -> list:
        p = self.project
        return ask(self.factory, question, persona=persona, project_id=p.pid)["matches"]

    def setUp(self):
        super().setUp()
        self.project = self.new(title="Fresh")

    def test_FR_TM3_AC_10_a_run_of_the_checks_for_all_projects_is_itops_and_a_change_is_the_reach(self):
        got = self.matches("Run the IT checks on all projects, what would fail?")
        self.assertNotIn("scope_reach", got)
        self.assertTrue(any("itops" in m for m in got), got)
        for q in ("Check the modules on all projects, what would fail?", "Would the runners for all projects work?"):
            self.assertIsNone(scope_reach_chat.answer(self.factory, q, None, "it"), q)
        for q in ("What would turning modules on for all projects change?",
                  "Which projects would a change of modules for all projects reach?",
                  "What would happen if I enable the security automation for all projects",
                  "Preview switching the models for every project"):
            self.assertEqual(self.matches(q, "it"), ["scope_reach"], q)

    def test_FR_MDL1_AC_12_a_plan_for_the_model_routing_and_a_failed_cell_are_not_an_endpoint_fix(self):
        got = self.matches("fix the model routing for the builder")
        self.assertNotIn("models_fix", got)
        self.assertIn("develop", got)
        self.assertNotIn("models_fix", self.matches("The model failed on cell 3, why?"))
        for q in ("The model failed on cell 3, why?", "fix the model routing for the builder", "model error in the log"):
            self.assertFalse(model_fix_chat.asks(q), q)
        for q in ("Fix the analyst's model endpoint", "my model is not working", "the analyst's model test fails",
                  "fix the analyst's model", "model endpoint error", "test the builder's model again"):
            self.assertTrue(model_fix_chat.asks(q), q)
            self.assertEqual(self.matches(q, "it"), ["models_fix"], q)

    def test_FR_ITD1_AC_9_a_requirement_not_declared_is_the_plan_s_question_not_the_detected_code_s(self):
        got = self.matches("which requirements are not declared in the plan?")
        self.assertNotIn("integrations_detected_declare", got)
        self.assertIn("spec", got)
        for q in ("What does the code connect to that is not declared?", "undeclared integrations",
                  "which databases are not declared?", "detected integrations", "declare the detected integrations"):
            self.assertTrue(integration_detect_chat.asks(q), q)
        for q in ("which requirements are not declared in the plan?", "what is undeclared here?"):
            self.assertFalse(integration_detect_chat.asks(q), q)


if __name__ == "__main__":
    unittest.main()
