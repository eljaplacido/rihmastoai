"""FR-OBD1-AC-5 in a real browser (headless Chrome over the DevTools protocol): one part's Board.

The scanned stand-in project (tests/board_ui_base.py) is made of its main folder and a run folder kept as the part
"run 2". The Board's part filter narrows it to that part ("showing part run 2: N card(s)"), every card shown is the
part's, and the address keeps it, so ?part= opens the same Board. Ask Rihma about the part answers its counts and
takes you there. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402

from kernel import organic_board_part  # noqa: E402


class BoardPartUiTest(BoardUiCase):
    def test_FR_OBD1_AC_5_the_board_narrowed_to_a_part_and_back_dark_light_wide_narrow(self):
        b = self.browser
        n = organic_board_part.counts(self.project, "run 2")["total"]
        self.start()
        self.step("choose the part")
        self.board()
        b.wait("!!document.querySelector('[data-control=\"board_part\"]')", "the part filter")
        self.choose('[data-control="board_part"]', "run 2")
        b.wait("(document.querySelector('[data-key=\"ob-part-said\"]') || {}).textContent === "
               f"'showing part run 2: {n} card(s)'", "the part's own words")
        self.assertEqual(b.eval("document.querySelectorAll('.ob-card').length"), n)
        self.assertIn("part=run%202", b.eval("location.hash"))
        self.fits()
        self.step("the address opens the same Board, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.board("?part=run%202")
        b.wait("!!document.querySelector('[data-key=\"ob-part-said\"]')", "the part's own words")
        self.choose('[data-control="board_part"]', "")
        b.wait("!document.querySelector('[data-key=\"ob-part-said\"]')", "every part again")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
