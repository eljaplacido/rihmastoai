"""Inspired by nature, in a real browser (FR-NAT1; M-048).

Settings has the Inspired by nature card: every organism with its mechanism and where it lives now, the ones not
built yet naming their open item; Suomeksi switches it to Finnish; each row's Take me there opens its view. Ask
Rihma "which organisms inspired Rihmasto?" answers by rule. Dark at 1440 px, light at 390 px: nothing sideways, every
control named, no console error, failed request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_tools import SquareToolsUi  # noqa: E402

CARD = "document.querySelector('[data-id=\"organisms_card\"]')"


class OrganismsUiTest(SquareToolsUi):
    def test_FR_NAT1_AC_1_the_card_in_english_and_finnish_with_take_me_there(self):
        b = self.browser
        self.sign_in()
        self.dark()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/settings"})
        b.wait(f"{CARD} && {CARD}.querySelectorAll('.org-row').length >= 8", "the organisms", 60)
        b.eval(f"{CARD}.scrollIntoView()")
        text = b.eval(f"{CARD}.textContent")
        self.assertIn("slime-mould trail", text)
        self.assertIn("not built yet", text)
        self.check("the organisms card")
        b.click('[data-key="org-lang"]', what="Suomeksi")
        b.wait(f"{CARD}.textContent.includes('sienirihmasto') && {CARD}.textContent.includes('rakennettu')",
               "the card in Finnish")
        b.click('[data-key="org-go:slime_mould"]', what="Take me there")
        b.wait("location.hash.includes('ledger')", "the ledger")
        b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})
        self.phone("the ledger after take me there")

    def test_FR_NAT1_AC_2_ask_rihma_explains_them(self):
        b = self.browser
        self.sign_in()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#assistant-fab')", "Ask Rihma's button")
        b.click("#assistant-fab", what="Ask Rihma")
        b.type("#as-q", "Which organisms inspired Rihmasto?")
        b.click("#as-send", what="Send")
        b.wait("(document.querySelector('#as-log .msg.bot:last-of-type') || {textContent: ''}).textContent"
               ".includes('mycelium')", "the organisms in Rihma's answer")
        self.check("ask rihma about the organisms")


if __name__ == "__main__":
    unittest.main()
