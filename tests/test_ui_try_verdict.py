"""A tester's verdict on a fix in the build they try, in a real browser (FR-SGA1-AC-10; M-176).

The game's reports are collected and a tester's own Try it report was decided for the main build. The tester signs in
as an end user and opens Try it: the fixed sinking boat takes Works now, and reads You confirmed it; their own report
takes Still broken with what still happens, which files a new change naming the report and the build, and Your
reports say they reopened it. Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error,
failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import SquareActsUi  # noqa: E402

TESTER = "Tess Tester"
BOAT = "SS-1:r1.boat-sinks"


class TryVerdictUiTest(SquareActsUi):
    @classmethod
    def seed(cls) -> None:
        from kernel.canon import Canon
        from kernel.change import submit

        card = submit(cls.game, persona="end_user", person=TESTER, text="The map is too dark at dusk")
        with Canon(cls.game).edit_card(card["id"]) as c:
            c["payload"].update(source="end_user", person=TESTER)
        Canon(cls.game).decide(card["id"], "accept", person="Pia Owner", persona="product_owner",
                               reason="fixed in the next build")
        cls.mine = f"tryit:{card['id']}"

    def try_it(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.game.pid}/try"})
        b.wait("!!document.querySelector('#tb-test-h') && !!document.querySelector('.tb-item')", "Try it per build", 60)
        b.eval("(() => { const s = document.querySelector('[data-key=\"tb-build\"]'); if (s && s.value !== 'main') {"
               " s.value = 'main'; s.dispatchEvent(new Event('change')); } })()")
        b.wait(f"!!document.querySelector('[data-key=\"tb-confirm:{BOAT}\"], .tb-verdict .chip')", "the verdicts", 30)

    def test_FR_SGA1_AC_10_a_tester_says_works_now_or_still_broken_in_the_build_they_try(self):
        b = self.browser
        self.sign_in(persona="end_user", person=TESTER)
        self.try_it()
        self.check("try it with verdicts")
        b.click(f'[data-key="tb-confirm:{BOAT}"]', what="Works now")
        self.toast("Confirmed: it works in")
        b.wait("Array.from(document.querySelectorAll('.tb-verdict')).some((x) => /You confirmed it/.test(x.textContent))",
               "the confirmed chip", 30)

        b.click(f'[data-key="tb-reopen:{self.mine}"]', what="Still broken (shows the words)")
        b.type(f'[data-key="tb-words:{self.mine}"]', "still too dark at dusk on the pier")
        b.click(f'[data-key="tb-reopen:{self.mine}"]', what="Still broken")
        said = self.toast("Filed again as C-")
        self.assertIn("main", said)
        b.wait("document.querySelector('#tb-yours-h').closest('.card').innerText.includes('You reopened it in')",
               "Your reports say it was reopened", 30)
        events = [r["event"] for r in self.game.ledger().records()]
        self.assertTrue(any(e["kind"] == "try_fix_confirmed" and e["payload"]["person"] == TESTER for e in events))
        self.assertTrue(any(e["kind"] == "try_fix_reopened" and e["payload"]["person"] == TESTER for e in events))
        self.phone("try it after the verdicts")


if __name__ == "__main__":
    unittest.main()
