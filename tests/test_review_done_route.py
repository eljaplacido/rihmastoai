"""Ask Rihma: "mark the review done" is the Review's own done act, not a task's (CO-15, FR-REV2-AC-3,
kernel/review_chat.py). In a project and at the platform it proposes review_done (POST /api/review/done, with the
project in one and nothing outside), Take me there opens that Review; "mark T-003 done: ..." is still a task's and
"mark the card done" stays the Board's. "What changed since I last looked?" names the moves and the next step.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assistant, review_marks, review_scorecard  # noqa: E402
from kernel.assistant import ui_map  # noqa: E402

AINO, DEV = "Aino Example", "developer"
PHRASES = ("mark the review done", "mark my review done", "I reviewed everything",
           "mark the review done for this project")


class ReviewDoneRouteTest(FactoryTestCase):
    def test_FR_REV2_AC_3_mark_the_review_done_proposes_review_done_in_a_project_and_at_the_platform(self):
        p = self.new(title="Equipment loans")
        for said in PHRASES:
            out = assistant.ask(self.factory, said, persona=DEV, project_id=p.pid, person=AINO)
            prop = out["propose"][0]["args"]
            self.assertEqual((prop["op"], prop["call"]["method"], prop["call"]["path"]),
                             ("review_done", "POST", "/api/review/done"), said)
            self.assertEqual(prop["call"]["body"], {"project": p.pid}, said)
            self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/review", "control": "mark_all_reviewed"}, said)
            out = assistant.ask(self.factory, said, persona=DEV, person=AINO)
            prop = out["propose"][0]["args"]
            self.assertEqual((prop["op"], prop["call"]["body"]), ("review_done", {}), said)
            self.assertEqual(out["navigate"], {"route": "#/review", "control": "mark_all_reviewed"}, said)
        synonyms = next(c for c in ui_map()["controls"] if c["id"] == "mark_all_reviewed")["synonyms"]
        self.assertIn("mark the review done", synonyms)

    def test_FR_REV2_AC_3_a_task_s_done_and_the_board_s_card_keep_their_own_answers(self):
        p = self.new(title="Equipment loans")
        out = assistant.ask(self.factory, "mark T-003 done: the suite passed at abc123", persona=DEV,
                            project_id=p.pid, person=AINO)
        self.assertNotEqual([x["args"].get("op") for x in out["propose"] if x.get("action") == "act"][:1],
                            ["review_done"])
        out = assistant.ask(self.factory, "mark the card done", persona=DEV, project_id=p.pid, person=AINO)
        self.assertNotIn("review_done", [x["args"].get("op") for x in out["propose"] if x.get("action") == "act"])
        # Finding 11: interrogative questions about a review must not propose review_done
        for q in ("when is the review done?", "how do I know when the review is done?",
                  "is the code review done?", "is the review done?", "was the review done?",
                  "has the review been done?", "check whether the review is done"):
            out = assistant.ask(self.factory, q, persona=DEV, project_id=p.pid, person=AINO)
            ops = [x["args"].get("op") for x in out["propose"] if x.get("action") == "act"]
            self.assertNotIn("review_done", ops, (q, out))
        # Direct declarative still works
        out = assistant.ask(self.factory, "review done", persona=DEV, project_id=p.pid, person=AINO)
        self.assertEqual(out["propose"][0]["args"]["op"], "review_done")

    def test_FR_REV2_AC_3_what_changed_since_i_last_looked_names_the_moves_and_the_next_step(self):
        p = self.new(title="Equipment loans")
        before = {"areas": [{"area": "health", "title": "Health"}],
                  "rows": [{"project": p.pid, "title": "Equipment loans", "cells": {"health": {"state": "ok"}}}]}
        now = {"areas": before["areas"],
               "rows": [{"project": p.pid, "title": "Equipment loans",
                         "cells": {"health": {"state": "failing", "why": "the suite failed",
                                              "evidence_href": f"#/p/{p.pid}/checks", "fix": None}}}]}
        with mock.patch.object(review_scorecard, "_grid", return_value=before):
            review_marks.done(self.factory, person=AINO, persona=DEV, project=p.pid)
        with mock.patch.object(review_scorecard, "_grid", return_value=now):
            out = assistant.ask(self.factory, "what changed since I last looked?", persona=DEV, project_id=p.pid,
                                person=AINO)
        self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/review", "control": "review_scorecard"})
        self.assertIn("1 area got worse", out["answer"])
        self.assertIn("Next: open Equipment loans's health", out["answer"])
        self.assertEqual(out["propose"][0], {"action": "open", "args": {"route": f"#/p/{p.pid}/checks"},
                                             "why": "Open Equipment loans: Health", "project": p.pid})
        self.assertEqual(out["propose"][1]["args"]["op"], "review_done")


if __name__ == "__main__":
    unittest.main()
