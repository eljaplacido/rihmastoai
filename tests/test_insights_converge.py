"""Do agent runs converge (FR-INS2-AC-8, M-201): the AI architect's card counts the tasks that passed the gate in the
first round, the ones going round (three rounds or more), verifier disagreements and flaky reruns, each task a row
with its link; with no gate it is not measured with how to measure it, never 0; Ask Rihma answers it by rule."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import insights_chat, insights_lens, insights_lens_converge  # noqa: E402


def gate(project, task, rnd, verdict, **signals):
    project.log("gate", {"task": task, "round": rnd, "verdict": verdict, "signals": signals})


class ConvergeTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.shop = self.new(title="Shop")

    def card(self, project=None):
        m = insights_lens.lens(self.factory, "ai_architect", project)
        return {q["id"]: q for q in m["questions"]}["converge"]

    def test_FR_INS2_AC_8_no_gate_is_not_measured_with_how(self):
        q = self.card()
        self.assertEqual(q["state"], "not_measured")
        self.assertIn("To measure it", q["answer"])
        self.assertNotIn(" 0 of", q["answer"])

    def test_FR_INS2_AC_8_first_round_passes_and_tasks_going_round(self):
        gate(self.shop, "T-001", 0, "passed")
        for rnd in range(3):
            gate(self.shop, "T-002", rnd, "failed" if rnd < 2 else "passed", tests="passed",
                 verifier="failed" if rnd == 0 else "passed")
        self.shop.log("reflex_retry", {"task": "T-002"})
        r = insights_lens_converge.rounds(self.factory, None)
        self.assertEqual(r["tasks"][(self.shop.pid, "T-002")], 3)
        self.assertEqual(r["disagree"], 1)
        self.assertEqual(r["reruns"], 1)
        q = self.card(self.shop)
        self.assertIn("1 of 2 tasks passed the gate in the first round", q["answer"])
        self.assertEqual(q["figure"]["value"], 1)
        row = q["rows"][0]
        self.assertEqual(row["href"], f"#/p/{self.shop.pid}/tasks/T-002")
        self.assertEqual(row["state"], "look")
        self.assertIn("verifier disagreed", row["why"])
        self.assertTrue(q["action"])

    def test_FR_INS2_AC_8_ask_rihma_answers_the_card_by_rule(self):
        gate(self.shop, "T-001", 0, "passed")
        self.assertEqual(insights_chat.card_of(insights_lens_converge.ASK), "converge")
        got = insights_chat.answer(self.factory, "Do my agent runs converge?", None, "ai_architect")
        self.assertEqual(got["by"], "rule")
        self.assertIn("first round", got["answer"])
        from kernel import assistant

        chained = assistant.ask(self.factory, insights_lens_converge.ASK, persona="ai_architect")
        self.assertIn("first round", chained["answer"])


if __name__ == "__main__":
    unittest.main()
