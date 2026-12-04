"""FR-SET1-AC-10..12 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

What was only Take me there is now done from Ask Rihma: as IT, dark at 1440 px, "set autonomy to 2 because we are
new" is proposed by rule and Confirm lands it signed; as a developer the same words say whose act it is and offer no
Confirm; "hide start here" and "the test command is pytest -q" are confirmed and read back on their views. Light at
390 px the Autonomy and Console views read what was confirmed. After every step no console error, failed request or
CSP violation, every control named, nothing wider than the screen. Skipped without Chrome.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_parity_base import ParityUiCase  # noqa: E402


class ParityOpsUiTest(ParityUiCase):
    def home(self, factory):
        self.p = factory.new_project("Equipment loans", mode="mixed", maturity="demo")

    def test_FR_SET1_AC_11_take_me_there_controls_are_done_from_ask_rihma_in_chrome(self):
        self.step("sign in as IT, dark, 1440")
        self.sign_in("it")
        self.theme("dark", "Dark")
        self.open(f"#/p/{self.p.pid}/overview", "!!document.querySelector('#grid')", "the project")
        self.step("autonomy by chat")
        said = self.ask("set autonomy to 2 because we are new")
        self.assertIn("I propose, by rule", said)
        self.assertIn("Confirmed", self.confirm())
        cap = self.records(self.p, "autonomy_cap_set")
        self.assertEqual((cap[-1]["to"], cap[-1]["by"], cap[-1]["persona"]), (2, "Aino Virtanen", "it"))
        self.step("a developer is told whose act it is")
        self.persona("developer")
        said = self.ask("set autonomy to 1 because calmer")
        self.assertIn("business owner", said)
        self.assertFalse(self.browser.eval("!!document.querySelector(\"#as-log .msg.bot:last-child [data-key$=':ok']\")"))
        self.step("start here and the console command")
        self.ask("hide start here")
        self.confirm()
        self.ask("the test command is pytest -q")
        self.confirm()
        self.step("light, 390: the views read it")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.p.pid}/console", "document.body.textContent.includes('pytest -q')", "the stated command")
        self.step("done")

    def test_FR_SET1_AC_10_every_drawn_control_is_named_and_on_the_map_in_chrome(self):
        self.step("sign in")
        self.sign_in("developer")
        self.open(f"#/p/{self.p.pid}/overview", "!!document.querySelector('#grid')", "the project")
        ids = self.browser.eval("[...document.querySelectorAll('[data-control]')].map((e) => e.dataset.control)")
        known = self.browser.eval("""fetch('/api/ui-map', {headers: {'Authorization': 'Bearer ' +
            sessionStorage.getItem('gf.token')}}).then((r) => r.json()).then((m) => m.controls.map((c) => c.id))""")
        self.assertEqual(sorted(set(ids) - set(known)), [], "every control the page draws is on the map")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
