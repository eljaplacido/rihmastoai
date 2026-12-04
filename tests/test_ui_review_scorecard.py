"""FR-REV2-AC-4 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py): Now vs when
you last looked on a project's Review.

A developer marks the review seen while the project's Health is fine and its data needs a look; then Health fails
and the data is fine. The Review opens with Now vs when you last looked: Health got worse (or is a new problem) with
was and now chips, each a glyph and a word, Open to its evidence and Fix in Rihma suggests; the data is resolved.
The scorecard is the grid kernel/review_scorecard.py reads, set for the test (the server runs in this process).
Dark at 1440 px and light at 390 px; after every step no console error, failed request or CSP violation, every
control named, nothing wider than the screen. Skipped without Chrome. The builder does not run it (the integrator
does).
"""

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_review_scorecard import grid  # noqa: E402
from test_ui_shape_models import PERSON  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import modules, review_scorecard  # noqa: E402

MOVES = "document.querySelector('[data-control=\"review_scorecard\"]')"


class ReviewScorecardUiTest(ParityUiCase):
    def home(self, factory):
        modules.set_modules(factory, person=PERSON, persona="it", preset="full")   # chosen: no first-run dialog
        self.p = factory.new_project("Equipment loans", mode="mixed", maturity="demo")

    def done_records(self) -> int:
        return len(self.p.ledger().of_kind("review_done"))

    def test_FR_REV2_AC_4_the_review_lists_what_moved_since_the_person_last_looked(self):
        b, pid = self.browser, self.p.pid
        seen = grid(pid, "Equipment loans", health="ok", data="look")
        now = grid(pid, "Equipment loans", health="failing", data="ok")
        for mode, label, narrow in (("dark", "Dark", False), ("light", "Light", True)):
            self.step(f"sign in as a developer, {mode}")
            self.sign_in("developer")
            self.theme(mode, label)
            if narrow:
                self.narrow()

            self.step(f"mark the review seen, {mode}")
            with mock.patch.object(review_scorecard, "_grid", return_value=seen):
                self.open(f"#/p/{pid}/review", "!!document.querySelector('[data-control=\"mark_all_reviewed\"]')",
                          "the project's Review")
                n = self.done_records()
                b.click('[data-control="mark_all_reviewed"]', what="Mark all as seen")
                end = time.monotonic() + 10
                while time.monotonic() < end and self.done_records() <= n:
                    time.sleep(0.2)
                self.assertEqual(self.done_records(), n + 1)
                kept = self.p.ledger().of_kind("review_done")[-1]["event"]["payload"]
                self.assertEqual(kept["scorecard"], {pid: {"health": "ok", "data": "look"}})

            self.step(f"a check fails, the Review again, {mode}")
            with mock.patch.object(review_scorecard, "_grid", return_value=now):
                self.open(f"#/p/{pid}/review", f"!!{MOVES} && !!{MOVES}.querySelector('.rv-move')",
                          "Now vs when you last looked")
                said = b.eval(f"{MOVES}.textContent")
                self.assertIn("Now vs when you last looked", said)
                self.assertIn("got worse", said)
                self.assertIn("resolved", said)
                first = b.eval(f"{MOVES}.querySelector('.rv-move').textContent")
                self.assertIn("Health", first, "worst first")
                chips = b.eval(f"[...{MOVES}.querySelector('.rv-move').querySelectorAll('.chip')]"
                               ".map((c) => [!!c.querySelector('svg'), c.textContent.trim()])")
                self.assertEqual(len(chips), 2, "was and now")
                self.assertTrue(all(glyph and word for glyph, word in chips), chips)
                self.assertTrue(b.eval(f"!!{MOVES}.querySelector('[data-key^=\"rv-move-open:\"]')"), "Open")
                self.assertTrue(b.eval(f"!!{MOVES}.querySelector('[data-key^=\"rv-move-fix:\"]')"), "Fix")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
