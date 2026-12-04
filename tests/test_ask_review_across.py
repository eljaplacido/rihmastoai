"""Ask Rihma's "what should I review?" with no project open: answered from the Review's own records (kernel/review.py),
counted by group with the first item to look at and the next step, on the Review page; never a description of the
page. Reading only: nothing is written."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import ask_records_across as across  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class ReviewAcrossTest(FactoryTestCase):
    def test_each_review_question_is_answered_from_the_records_on_the_review_page(self):
        for q in ("what should I review?", "what needs my review?", "what is waiting for review?"):
            out = ask(self.factory, q, persona="product_owner")
            self.assertEqual(out["navigate"]["route"], "#/review", q)
            self.assertEqual(out["navigate"]["control"], "review_mark", q)
            self.assertNotIn("Review shows", out["answer"], q)
            self.assertIn("Since", out["answer"], q)

    def test_nothing_new_says_so_with_the_window_it_read(self):
        out = across.to_review(self.factory, None, "product_owner", "what should I review?")
        self.assertIn("nothing new", out["answer"])
        self.assertIn("last 24 hours", out["answer"])
        self.assertEqual(out["propose"], [])

    def test_a_waiting_card_is_counted_and_named_first(self):
        project = self.new()
        from kernel.canon import Canon

        Canon(project).card("go_ahead", "Who approves a loan?", body="decides the workflow", blocking=True)
        out = across.to_review(self.factory, None, "business_owner", "what should I review?")
        self.assertIn("waiting on you", out["answer"])
        self.assertIn("Who approves a loan?", out["answer"])
        self.assertIn("Next:", out["answer"])

    def test_the_home_card_question_stays_the_home_cards(self):
        out = ask(self.factory, "what did agents ship since I last looked?", persona="product_owner")
        self.assertEqual(out["navigate"]["control"], "review_card")

    def test_reading_writes_nothing(self):
        home = Path(self.factory.home)
        home.mkdir(parents=True, exist_ok=True)
        before = sorted(p.name for p in home.rglob("*"))
        across.to_review(self.factory, None, "product_owner", "what should I review?")
        self.assertEqual(sorted(p.name for p in home.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
