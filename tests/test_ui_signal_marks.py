"""A signal's drawer on the Square acts on it in a real browser (FR-SGA1-AC-10; M-172).

The game's reports are collected. A product owner opens the fixed sinking-boat report: its loop ends in Told, waiting,
until Mark as told keeps how they were told with the person's name, and the step reads ok. Reopen: it still happens
counts it open again with the words; a signal marked noise takes Not noise after all and counts again. Checked at
1440 and 390 pixels: nothing sideways, every control named, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import DRAWER, SquareActsUi  # noqa: E402

BOAT = "SS-1:r1.boat-sinks"
MAP = "SS-1:r2.map-too-dark"


class SignalMarksUiTest(SquareActsUi):
    def open_signal(self, ref: str) -> str:
        self.browser.click(f'[data-key="sq-sig:{ref}"]', what=ref)
        return self.browser.wait(DRAWER, f"the drawer of {ref}")

    def test_FR_SGA1_AC_10_mark_as_told_reopen_and_not_noise_from_a_signal_s_drawer(self):
        b = self.browser
        self.sign_in()
        self.square()
        text = self.open_signal(BOAT)
        self.assertIn("Said back", text)                              # the loop's sixth step, in plain words
        self.check("the signal drawer")
        b.type('[data-key="sq-told-how"]', "replied in the issue")
        b.click('[data-key="td:sq-tr-told"]', what="Mark as told")
        self.toast("told")
        text = self.open_signal(BOAT)
        self.assertIn("Told by Aino Example", text)
        self.assertIn("replied in the issue", text)
        self.assertFalse(b.eval("!!document.querySelector('[data-key=\"td:sq-tr-told\"]')"))   # told once

        b.type('[data-key="sq-act-why"]', "it still sinks when two crates are loaded")
        b.click('[data-key="td:sq-tr-reopen"]', what="Reopen: it still happens")
        self.toast("open again")
        text = self.open_signal(BOAT)
        self.assertIn("Reopened by Aino Example", text)
        self.close_drawer()

        # noise, then not noise after all
        self.open_signal(MAP)
        b.type('[data-key="sq-noise-why"]', "a test run")
        b.click('[data-key="td:sq-tr-noise"]', what="Mark as noise")
        self.toast("noise")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square?project={self.game.pid}&trace={MAP}"})
        text = b.wait(DRAWER, "the noise signal's drawer")
        self.assertIn("Marked noise by Aino Example", text)
        b.type('[data-key="sq-act-why"]', "a real report after all")
        b.click('[data-key="td:sq-tr-unmark"]', what="Not noise after all")
        self.toast("counts again")
        self.phone("the square after the marks")


if __name__ == "__main__":
    unittest.main()
