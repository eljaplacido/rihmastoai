"""Ask Rihma is never clueless (FR-ASK1-AC-40): a question nothing matched, with no project open or the model failing,
gets what Rihma can answer, the nearest real step and questions to try built only from what is really there, with
Take me there always set; never "could not match"."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import ask_clueless  # noqa: E402
from kernel.ask_records import CAN_ACROSS  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.model import FakeModel  # noqa: E402

ODD = "frobnicate the zorblax quietly"


class NeverCluelessTest(FactoryTestCase):
    def test_FR_ASK1_AC_40_nothing_matched_still_says_what_rihma_can_answer_and_the_next_step(self):
        empty = ask(self.factory, ODD, persona="developer")
        self.assertNotIn("could not match", empty["answer"])
        self.assertIn(CAN_ACROSS, empty["answer"])
        self.assertIn("No project is here yet", empty["answer"])
        self.assertEqual(empty["navigate"], {"route": "#/projects", "control": "adopt_project"})
        self.assertEqual(empty["suggest"], ["How do I adopt a project?"])
        self.assertEqual(empty["by"], "rule")
        p = self.new(title="Loans")
        later = ask(self.factory, ODD, persona="developer")
        self.assertIn("Next:", later["answer"])
        self.assertTrue(later["navigate"]["route"].startswith("#/"))
        self.assertIn("Which project needs what?", later["suggest"])
        self.assertNotIn("What waits on me?", later["suggest"])       # nothing waits: not suggested
        Canon(p).card("change", "Show overdue loans first", refs={})
        self.assertIn("What waits on me?", ask_clueless.suggestions(self.factory))

    def test_FR_ASK1_AC_40_a_failing_model_falls_back_to_the_same_and_says_what_the_model_did(self):
        self.new(title="Loans")
        out = ask(self.factory, ODD, persona="developer", model=FakeModel({"assistant": ["no json here at all"]}))
        self.assertNotIn("could not answer that just now", out["answer"])
        self.assertIn(CAN_ACROSS, out["answer"])
        self.assertIn("no usable answer", out["note"])
        self.assertTrue(out["navigate"]["route"].startswith("#/"))


if __name__ == "__main__":
    unittest.main()
