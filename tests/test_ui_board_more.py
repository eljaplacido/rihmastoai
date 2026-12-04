"""FR-OBD1-AC-1 in a real browser (headless Chrome over the DevTools protocol): more of the work on the Board.

The scanned stand-in project (tests/board_ui_base.py) with a GitHub origin answered by a fake gh: its commits are
Done cards, its open issue a Backlog card and its pull request a Review card, each saying its source; Rihma's own
proposal is a dashed "suggested" card whose Apply opens the fix's own confirmation first (cancelled here). A
hosted card's drawer offers where it is hosted. Dark at 1440 px, then light at 390 px; after every step no console
error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped when Chrome is
not installed.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402

FIX = {"id": "status.scan:p", "cause": "status.scan", "title": "Scan the project again", "op": "scan_project",
       "critical": False, "writes": {}, "area": "status", "impact": "the Board is old", "priority": "P1"}


class BoardMoreUiTest(BoardUiCase):
    hosted = True

    @classmethod
    def prepare(cls):
        p = mock.patch("kernel.fixes_hub.suggest", return_value=[FIX])
        p.start()
        cls.patches.append(p)

    def test_FR_OBD1_AC_1_commits_hosted_items_and_rihmas_proposals_are_cards_dark_light_wide_narrow(self):
        b = self.browser
        self.start()
        self.step("the Board with commits, hosted items and a proposal, dark and wide")
        self.board()
        b.wait("!!document.querySelector('.ob-sum')", "the summary by source")
        summary = b.eval("document.querySelector('.ob-sum').textContent")
        for words in ("commits", "hosted issues", "pull requests", "Rihma's proposals"):
            self.assertIn(words, summary)
        b.wait("[...document.querySelectorAll('.ob-card.col-review')].some((e) => e.textContent.includes('#15'))",
               "the pull request in Review")
        b.wait("[...document.querySelectorAll('.ob-card.col-backlog')].some((e) => e.textContent.includes('#12'))",
               "the issue in Backlog")
        if b.eval("!document.querySelector('.ob-card.suggested') && !!document.querySelector('[data-key=\"ob-more:main|backlog\"]')"):
            b.click('[data-key="ob-more:main|backlog"]', what="show more Backlog cards")
        b.wait("!!document.querySelector('.ob-card.suggested')", "Rihma's proposal, dashed")
        self.fits()
        self.step("a hosted card's drawer")
        b.eval("[...document.querySelectorAll('.ob-card')].find((e) => e.textContent.includes('#15')).click() || true")
        drawer = self.drawer_text()
        self.assertIn("pull request", drawer.lower())
        b.wait("!!document.querySelector('#td-drawer [data-key=\"td:ob-hosted\"]')", "Open where it is hosted")
        self.close_drawer()
        self.step("Apply Rihma's proposal: its confirmation first, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.eval("document.querySelector('[data-control=\"ob_proposal_apply\"]').click() || true")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the fix's confirmation")
        modal = b.eval("document.querySelector('#modal').textContent")
        self.assertIn("Scan the project again", modal)                  # the fix's own words, before anything runs
        b.click("#modal .btn", text="Cancel", what="Cancel")
        b.wait("!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the confirmation closed")
        self.assertEqual(len(self.project.ledger().of_kind("project_scanned")), 1)   # nothing ran
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
