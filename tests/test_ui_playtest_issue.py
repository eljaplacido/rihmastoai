"""Eight lenses, convergence and a play-test issue in a real browser (FR-INS2-AC-8, FR-INS2-AC-9, FR-INS2-AC-10;
M-194, M-201, M-199).

On the Insights fixture: the lens switcher offers eight lenses; the product owner, operations and compliance each
read three to five questions of their own; the AI architect's lens asks whether agent runs converge, said not
measured (no build ran through the gate) with how, never 0. On the game's play-test map, Report an issue in the
header files what went wrong at the ford as a defect card, signed (playtest_issue_reported), and the ford's row then
shows it reported, with the card linked from "reported from play". Checked at 1440 and 390 pixels: nothing
sideways, every control named, no console error, failed request or CSP violation. Skipped when Chrome or git is not
installed. Written for the integrator; never run by the building wave.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insights_capacity_ui import PERSON, CapacityUiCase  # noqa: E402

LENSES = ["business_owner", "product_owner", "developer", "it", "operations", "compliance", "end_user", "ai_architect"]
CARDS = "Array.from(document.querySelectorAll('.lq')).map((x) => x.dataset.question)"


class PlaytestIssueUiTest(CapacityUiCase):
    def test_FR_INS2_AC_10_eight_lenses_converge_and_an_issue_reported_from_play_shows_on_its_part(self):
        b = self.browser
        self.sign_in("end_user")
        self.go("#/insights?lens=product_owner", "!!document.querySelector('.lq')", "the product owner's lens")
        self.assertEqual(b.eval("Array.from(document.querySelectorAll('.lq-lenses [data-lens]')).map((x) => x.dataset.lens)"),
                         LENSES)
        for lens in ("product_owner", "operations", "compliance"):
            self.go(f"#/insights?lens={lens}",
                    f'document.querySelector(\'.lq-lenses [data-lens="{lens}"]\')?.getAttribute("aria-pressed")'
                    ' === "true" && !!document.querySelector(".lq")', f"the {lens} lens")
            cards = b.eval(CARDS)
            self.assertTrue(3 <= len(cards) <= 5, (lens, cards))
        self.go("#/insights?lens=ai_architect", "!!document.querySelector('[data-question=converge]')",
                "the AI architect's convergence card")
        converge = self.text("[data-question=converge]")
        self.assertIn("Not measured", converge)
        self.assertNotRegex(converge, r"\b0 of 0\b")
        self.check("eight lenses 1440")

        self.go(f"#/p/{self.game.pid}/insights?lens=end_user", "!!document.querySelector('.pt-row[data-part=ford]')",
                "the play-test map")
        b.click('[data-key="pti-open"]', what="Report an issue")
        b.wait("!!document.querySelector('#pti-text')", "the report dialog")
        b.eval("document.querySelector('#pti-part').value = 'ford'")
        b.type("#pti-text", "the followers wait on the far bank and never cross")
        b.click('[data-key="pti-send"]', what="Report it")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /filed/.test(t.textContent); })()",
               "the issue filed")
        rec = self.game.ledger().of_kind("playtest_issue_reported")[-1]["event"]["payload"]
        self.assertEqual((rec["subsystem"], rec["person"]), ("ford", PERSON))
        b.wait("/reported/.test(document.querySelector('.pt-row[data-part=ford]').textContent)", "the ford reported")
        b.click('[data-key="pti-reported"] summary', what="Expand reported from play")
        self.assertIn(rec["card"], self.text('[data-key="pti-reported"]'))
        b.click(".pt-row[data-part=ford]", what="Open the ford drawer")
        b.wait("!!document.querySelector('#td-drawer[open] [data-key=pt-drawer-reported]')",
               "reported issues in the row drawer")
        self.assertIn(rec["card"], self.text('#td-drawer[open] [data-key=pt-drawer-reported]'))
        b.eval("document.querySelector('#td-drawer').close()")
        b.click('[data-key="pt-record-open"]', what="Record a failed play-test")
        b.wait("!!document.querySelector('#pt-notes')", "the record dialog")
        b.eval("document.querySelector('#pt-part').value = 'ford'")
        b.click('[data-key="pt-v:failed"]', what="Failed in play")
        b.type("#pt-notes", "bridge gate blocks followers")
        b.click('[data-key="pt-record"]', what="Record it")
        b.wait("!!document.querySelector('[data-key=pt-fail-offer]')", "non-blocking offer to report what failed")
        self.assertFalse(b.eval("!!document.querySelector('#modal[open]')"), "failed verdict does not force a modal")
        self.check("play-test issue 1440")

        self.narrow()
        self.go(f"#/p/{self.game.pid}/insights?lens=end_user", "!!document.querySelector('.pt-row[data-part=ford]')",
                "the play-test map at 390")
        self.check("play-test issue 390")


if __name__ == "__main__":
    unittest.main()
