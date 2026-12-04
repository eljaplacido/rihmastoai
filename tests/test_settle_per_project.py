"""Settling Rihma's proposals is counted per project (FR-ASK1-AC-32, M-289): with no project open the answer, the
proposal's summary and the batch's own sentence each name every project with its count, largest first; inside a
project only that project's count is said. Two generic projects: Alpha with two change cards Rihma defers, Beta with
one.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import decide_apply, decide_chat, decide_queue  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.people import PERSONAS  # noqa: E402

PERSON = "Aino Example"


class SettlePerProject(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.alpha = self.new(title="Alpha")
        self.beta = self.new(title="Beta")
        for title in ("Send a weekly summary", "Add a dark theme"):
            Canon(self.alpha).card("change", title)
        Canon(self.beta).card("change", "Show the opening hours")
        self.clock.advance(hours=2)

    def test_FR_ASK1_AC_32_the_queue_proposal_counts_each_project_largest_first(self):
        q = decide_queue.queue(self.factory, persona="product_owner", holding_of=lambda pid: PERSONAS)
        self.assertEqual([(r["title"], r["count"]) for r in q["proposal"]["by_project"]], [("Alpha", 2), ("Beta", 1)])

    def test_FR_ASK1_AC_32_with_no_project_open_the_answer_and_the_summary_say_alpha_2_beta_1_on_rihmasto(self):
        out = decide_chat.answer(self.factory, "settle what you can", None, "product_owner", holding=PERSONAS)
        self.assertIn("Alpha 2, Beta 1", out["answer"])
        prop = next(p for p in out["propose"] if p and p["action"] == "act")
        self.assertEqual(prop["args"]["summary"], "Settle 3 decisions: Alpha 2, Beta 1")
        self.assertEqual((prop["project"], prop["scope"]), (None, "platform"))

    def test_FR_ASK1_AC_32_inside_alpha_only_alphas_count_is_said(self):
        out = decide_chat.answer(self.factory, "settle what you can", self.alpha, "product_owner", holding=PERSONAS)
        prop = next(p for p in out["propose"] if p and p["action"] == "act")
        self.assertEqual(prop["args"]["summary"], "Settle 2 decisions in Alpha")
        self.assertNotIn("Beta", out["answer"])

    def test_FR_ASK1_AC_32_after_applying_the_sentence_names_the_count_per_project_and_any_left(self):
        out = decide_apply.apply(self.factory, person=PERSON, persona="product_owner",
                                 sign=lambda pid, deciders: deciders[0] if deciders else "product_owner")
        self.assertIn("3 decisions settled in 2 projects (Alpha 2, Beta 1)", out["said"])
        left = decide_apply.said(out["applied"][:1], [{"ref": "C-9", "why": "you may not decide it here"}])
        self.assertIn("(Alpha 1)", left)
        self.assertIn("1 left (C-9: you may not decide it here)", left)


if __name__ == "__main__":
    unittest.main()
