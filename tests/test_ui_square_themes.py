"""A theme on the Square renamed, merged and marked noise by a person in a real browser (FR-SGA1-AC-10; M-170).

The game's reports are collected and its playtest notes too. A product owner opens the map theme's drawer and names it
in their own words; the theme list reads the new name. The navigation theme is merged into the boats theme, whose
signals then include it. The fishing theme is marked noise with why, and leaves the list; it is said under Marked
noise with who and why, and Count it again brings it back. Checked at 1440 and 390
pixels: nothing sideways, every control named, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import DRAWER, PERSON, SquareActsUi  # noqa: E402

from kernel import signal_sources  # noqa: E402

NOTES = "playtest:docs/playtests"
THEMES = "Array.from(document.querySelectorAll('.sqs-theme-l')).map((x) => x.textContent)"


def theme(word: str) -> str:
    return f"Array.from(document.querySelectorAll('.sqs-theme-l')).find((x) => /{word}/i.test(x.textContent))"


class SquareThemesUiTest(SquareActsUi):
    @classmethod
    def seed(cls) -> None:
        signal_sources.connect(cls.factory, cls.game, NOTES, person=PERSON, persona="product_owner")

    def open_theme(self, word: str) -> str:
        self.browser.wait("!!" + theme(word), f"the {word} theme")
        self.browser.eval(theme(word) + ".click()")
        return self.browser.wait(DRAWER, f"the {word} theme's drawer")

    def test_FR_SGA1_AC_10_a_theme_is_renamed_merged_and_marked_noise_from_its_drawer(self):
        b = self.browser
        self.sign_in()
        self.square()
        self.open_theme("map")
        self.check("the theme drawer")
        b.eval("document.querySelector('[data-key=\"sq-th-name\"]').value = ''")
        b.type('[data-key="sq-th-name"]', "Night visibility")
        b.click('[data-key="td:sq-th-rename"]', what="Rename")
        self.toast("is named Night visibility")
        b.wait("!!" + theme("Night visibility"), "the renamed theme in the list", 30)

        self.open_theme("navigation")
        boats = b.eval("Array.from(document.querySelectorAll('[data-key=\"sq-th-into\"] option'))"
                       ".find((o) => /boat/i.test(o.textContent)).value")
        b.eval(f"(() => {{ const s = document.querySelector('[data-key=\"sq-th-into\"]'); s.value = {boats!r};"
               " s.dispatchEvent(new Event('change')); })()")
        b.click('[data-key="td:sq-th-merge"]', what="Merge into")
        self.toast("is merged into")
        b.wait("!" + theme("navigation"), "the merged theme gone from the list", 30)
        text = self.open_theme("boat")
        self.assertIn("merged in", text)
        self.close_drawer()

        self.open_theme("fishing")
        b.type('[data-key="sq-th-why"]', "a playtest of the fishing tutorial only")
        b.click('[data-key="td:sq-th-noise"]', what="Not a theme (noise)")
        self.toast("leave every count")
        b.wait("!" + theme("fishing"), "the noise theme gone from the list", 30)
        self.assertTrue(any("Night visibility" in t for t in b.eval(THEMES)))
        marked = b.wait("(document.querySelector('[data-key=\"sq-noise-themes\"]') || {}).textContent",
                        "the theme marked noise, said under What it is about", 30)
        self.assertIn("a playtest of the fishing tutorial only", marked)
        self.phone("the themes after the edits")
        b.click('[data-key="sq-th-unnoise:area:fishing"]', what="Count it again")
        self.toast("is a theme again")
        b.wait("!!" + theme("fishing"), "the theme counted again in the list", 30)
        b.wait("!document.querySelector('[data-key=\"sq-noise-themes\"]')", "no theme marked noise any more", 30)


if __name__ == "__main__":
    unittest.main()
