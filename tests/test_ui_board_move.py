"""FR-OBD1-AC-2 in a real browser (headless Chrome over the DevTools protocol): one click moves a card on the Board.

The scanned stand-in project (tests/board_ui_base.py). A card of its own work list has a one-click move to its next
column beside it; clicked, the card stands in that column, says who moved it and what its source still says, and
the ledger has the signed move. Its Undo takes it back. The drawer's Move to does the same for another column. Dark
at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402

from kernel import project_scan  # noqa: E402


class BoardMoveUiTest(BoardUiCase):
    def card(self, code):
        return next(c for c in project_scan.latest(self.project)["cards"] if c.get("code") == code)

    def test_FR_OBD1_AC_2_one_click_moves_a_card_signed_and_undo_takes_it_back_dark_light_wide_narrow(self):
        b = self.browser
        c = self.card("S1-4")
        self.start()
        self.step("the Board, a card's one-click move")
        self.board()
        b.wait(f"!!document.querySelector('[data-key=\"ob-move:{c['id']}\"]')", "the one-click move beside the card")
        b.click(f'[data-key="ob-move:{c["id"]}"]', what="Move the card to its next column")
        self.toast("Moved S1-4", "the move said")
        b.wait(f"!!document.querySelector('.ob-card.col-in_progress[data-card=\"{c['id']}\"]')", "the card moved")
        said = b.eval(f"document.querySelector('[data-card=\"{c['id']}\"]').textContent")
        self.assertIn("source still says", said)
        moves = self.project.ledger().of_kind("board_card_moved")
        self.assertEqual(len(moves), 1)
        self.fits()
        self.step("Undo the move, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click(f'[data-key="ob-unmove:{c["id"]}"]', what="Undo the move")
        self.toast("The move is taken back", "the undo said")
        self.assertEqual(len(self.project.ledger().of_kind("board_card_unmoved")), 1)
        self.step("the drawer's Move to")
        b.click(f'[data-key="ob-card:{c["id"]}"]', what="the card")
        self.drawer_text()
        b.click('#td-drawer [data-key="td:ob-move-to:done"]', what="Move to Done")
        self.toast("Moved S1-4 to done", "the move said")
        b.wait(f"!!document.querySelector('.ob-card.col-done[data-card=\"{c['id']}\"]') || "
               "!!document.querySelector('[data-key^=\"ob-done:\"]')", "the card in Done (or Done folded)")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
