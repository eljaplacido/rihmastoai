"""Producer, judges and decider in a real browser (FR-JDG1-AC-1, FR-JDG1-AC-3, FR-JDG1-AC-4; M-011).

The game of the Insights fixture has an open deploy gate card that touches security (a webhook token and the auth
flow). The business owner's lens on Insights shows the judgement quality card at its head without opening All
figures, and lists the card as missing a viewpoint; the compliance lens shows it too, the developer's does not. On
Decide the card carries its "Producer · Judges · Decider" line; as IT, Ask a viewpoint endorses it from the
security viewpoint, signed, and the line then counts the endorsement. Checked at 1440 and 390 pixels: nothing
sideways, every control named, no console error, failed request or CSP violation. Skipped when Chrome or git is not
installed. Written for the integrator; never run by the building wave.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insights_capacity_ui import CapacityUiCase  # noqa: E402

from kernel.canon import Canon  # noqa: E402

CARD_HEAD = "!!document.querySelector('[data-control=judgement_card] .card')"


class JudgementUiTest(CapacityUiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.card = Canon(cls.game).card("deploy_gate", "Rotate the webhook token and change the auth flow",
                                        body="the oauth token for the public webhook")

    def test_FR_JDG1_AC_3_the_judgement_card_heads_the_lens_and_decide_shows_who_produced_judged_and_decides(self):
        b, cid = self.browser, self.card["id"]
        self.sign_in("it")
        self.go("#/insights?lens=business_owner", CARD_HEAD + " && !!document.querySelector('.lq')",
                "the business owner's lens with the judgement card")
        self.assertFalse(b.eval("!!document.querySelector('details[open] [data-control=judgement_card]')"),
                         "the card is at the head of the lens, not inside All figures")
        b.wait(f"(() => {{ const t = document.querySelector('[data-control=judgement_card]').innerText;"
               f" return t.includes({cid!r}) && t.includes('Missing'); }})()", "the card missing a viewpoint")
        self.check("judgement business owner 1440")
        self.go("#/insights?lens=compliance", CARD_HEAD, "the compliance lens with the judgement card")
        self.go("#/insights?lens=developer", "!!document.querySelector('.lq')", "the developer's lens")
        self.assertFalse(b.eval("!!document.querySelector('.lq-bar ~ [data-control=judgement_card]')"),
                         "the developer's lens keeps it under All figures")

        self.go(f"#/p/{self.game.pid}/inbox", f"!!document.querySelector('[data-key=\"pjd:{cid}\"] p')",
                "the card's producer, judges and decider")
        line = self.text(f'[data-key="pjd:{cid}"]')
        self.assertIn("Producer:", line)
        self.assertIn("Decider:", line)
        self.check("judgement decide 1440")
        self.assertIn("Endorse as ", self.text(f'[data-key="{cid}:viewpoint"]'))
        self.assertFalse(b.eval(f"!!document.querySelector('[data-key=\"{cid}:endorse\"]')"),
                         "no duplicate endorse button")
        b.click(f'[data-key="{cid}:viewpoint"]', what="Endorse from missing viewpoint")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /Endorsed/.test(t.textContent); })()",
               "the endorsement said")
        rec = self.game.ledger().of_kind("card_endorsed")
        self.assertTrue(rec, "the endorsement is recorded")
        self.assertEqual(rec[-1]["event"]["payload"]["person"], "Aino Virtanen")
        b.wait(f"/1 endorsement/.test(document.querySelector('[data-key=\"pjd:{cid}\"]').innerText)",
               "the line counts the endorsement")

        self.narrow()
        self.go("#/insights?lens=product_owner", CARD_HEAD, "the product owner's lens at 390")
        self.check("judgement product owner 390")


if __name__ == "__main__":
    unittest.main()
