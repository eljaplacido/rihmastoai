"""Now vs when you last looked (FR-REV2-AC-1/2, kernel/review_scorecard.py): marking the review seen keeps the
scorecard as it was; the next review lists each area that moved since, worst first, with its evidence and fix, and
never says not measured as failed.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import review, review_marks, review_scorecard  # noqa: E402

AINO, DEV = "Aino Example", "developer"


def grid(pid: str, title: str, **cells: str) -> dict:
    """A scorecard grid with one project whose areas are in the states given."""
    return {"areas": [{"area": a, "title": a.capitalize()} for a in cells],
            "rows": [{"project": pid, "title": title, "own": False,
                      "cells": {a: {"state": s, "why": f"{a} is {s}", "evidence_href": f"#/p/{pid}/{a}",
                                    "fix": f"{a}.fix" if s in ("failing", "look", "gap") else None}
                                for a, s in cells.items()}}]}


class MovesTest(FactoryTestCase):
    def test_FR_REV2_AC_1_review_lists_the_scorecard_changes_since_the_person_last_looked(self):
        p = self.new(title="Equipment loans")
        first = review.review(self.factory, person=AINO, persona=DEV, project=p.pid, diffs=False)
        self.assertTrue(first["scorecard_moves"]["first"])
        self.assertIn("nothing to compare yet", first["scorecard_moves"]["said"])
        with mock.patch.object(review_scorecard, "_grid", return_value=grid(p.pid, "Equipment loans", health="ok",
                                                                           data="look", graph="failing")):
            review_marks.done(self.factory, person=AINO, persona=DEV, project=p.pid)
        kept = p.ledger().of_kind("review_done")[-1]["event"]["payload"]["scorecard"]
        self.assertEqual(kept, {p.pid: {"health": "ok", "data": "look", "graph": "failing"}})
        with mock.patch.object(review_scorecard, "_grid", return_value=grid(p.pid, "Equipment loans", health="failing",
                                                                           data="ok", graph="look")):
            r = review.review(self.factory, person=AINO, persona=DEV, project=p.pid, diffs=False)
        m = r["scorecard_moves"]
        self.assertEqual([(x["area"], x["direction"]) for x in m["rows"]],
                         [("health", "new_problem"), ("graph", "better"), ("data", "resolved")])
        self.assertEqual((m["worse"], m["better"]), (1, 2))
        self.assertEqual(m["rows"][0]["evidence_href"], f"#/p/{p.pid}/health")
        self.assertEqual(m["rows"][0]["fix"], "health.fix")
        self.assertIn("1 area got worse", r["headline"])

    def test_FR_REV2_AC_2_not_measured_is_never_said_as_failed_in_the_moves(self):
        p = self.new(title="Equipment loans")
        with mock.patch.object(review_scorecard, "_grid", return_value=grid(p.pid, "Equipment loans", health="ok",
                                                                           data="not_measured", graph="ok")):
            review_marks.done(self.factory, person=AINO, persona=DEV, project=p.pid)
        with mock.patch.object(review_scorecard, "_grid", return_value=grid(p.pid, "Equipment loans",
                                                                           health="not_measured", data="ok",
                                                                           graph="ok")):
            m = review_scorecard.moves(self.factory, AINO, p.pid)
        got = {x["area"]: x["direction"] for x in m["rows"]}
        self.assertEqual(got, {"health": "no_longer_measured", "data": "measured_now"})
        self.assertEqual(m["worse"], 0)
        for x in m["rows"]:
            self.assertNotIn("fail", (x["direction"] + x["now_word"]).lower())
        self.assertEqual(review_scorecard.direction("not_measured", "failing"), "new_problem")
        self.assertEqual(review_scorecard.direction("failing", "not_measured"), "no_longer_measured")


if __name__ == "__main__":
    unittest.main()
