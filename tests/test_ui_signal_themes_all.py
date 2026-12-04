"""Every open theme made a change at once on the Square in a real browser (FR-SGA1-AC-10; M-173).

The game's reports and playtest notes are collected, so it has several themes and no change yet. A product owner
clicks Make changes from all N open themes: one signed batch, a toast saying how many were made, and each theme's row
then links its change; the button is gone, as no open theme is left without one. Checked at 1440 and 390 pixels:
nothing sideways, every control named, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import PERSON, SquareActsUi  # noqa: E402

from kernel import signal_sources  # noqa: E402

NOTES = "playtest:docs/playtests"


class ThemesAllUiTest(SquareActsUi):
    @classmethod
    def seed(cls) -> None:
        signal_sources.connect(cls.factory, cls.game, NOTES, person=PERSON, persona="product_owner")

    def test_FR_SGA1_AC_10_every_open_theme_becomes_a_change_in_one_signed_click(self):
        b = self.browser
        self.sign_in()
        self.square()
        label = b.wait("(() => { const x = document.querySelector('[data-key=\"sq-themes-all\"]');"
                       " return x ? x.textContent : ''; })()", "Make changes from all open themes")
        self.assertRegex(label, r"Make changes from all \d+ open themes")
        self.check("the themes card")
        b.click('[data-key="sq-themes-all"]', what="Make changes from all open themes")
        self.toast("made from the open themes")
        b.wait("document.querySelectorAll('[data-key^=\"sq-theme-card:\"]').length >= 2"
               " && !document.querySelector('[data-key=\"sq-themes-all\"]')", "each theme linking its change", 30)
        cards = b.eval("Array.from(document.querySelectorAll('[data-key^=\"sq-theme-card:\"]')).map((x) => x.textContent)")
        self.assertTrue(all("C-" in c and "(open)" in c for c in cards), cards)
        batch = [r["event"]["payload"] for r in self.game.ledger().records()
                 if r["event"]["kind"] == "signal_themes_changed_all"]
        self.assertEqual(batch[-1]["person"], PERSON)                      # signed by the person who clicked
        self.phone("the themes with their changes")


if __name__ == "__main__":
    unittest.main()
