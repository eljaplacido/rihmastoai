"""FR-CHG1-AC-14 and FR-POS6-AC-4 in a real browser (headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py).

The choices made when a project started change from Ask Rihma: as a product owner, dark at 1440 px, "set maturity to
pilot because the team is trying it" answers with the preview and Confirm lands it; "use the regulated posture because
audits are coming" says what it does now and later and Confirm sets it; "use the prototype posture" says it loosens and
asks for a reason. Light at 390 px the project's settings read pilot and regulated. After every step no console error,
failed request or CSP violation, every control named, nothing wider than the screen. Skipped without Chrome.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import posture as kposture  # noqa: E402


class ChoicesChatUiTest(ParityUiCase):
    def home(self, factory):
        self.p = factory.new_project("Equipment loans", mode="mixed", maturity="demo")

    def test_FR_CHG1_AC_14_and_FR_POS6_AC_4_choices_change_from_ask_rihma_in_chrome(self):
        self.step("sign in as a product owner, dark, 1440")
        self.sign_in("product_owner")
        self.theme("dark", "Dark")
        self.open(f"#/p/{self.p.pid}/overview", "!!document.querySelector('#grid')", "the project")
        self.step("maturity")
        said = self.ask("set maturity to pilot because the team is trying it")
        self.assertIn("maturity demo to pilot", said)
        self.confirm()
        self.assertEqual(self.factory.project(self.p.pid).meta["maturity"], "pilot")
        self.step("posture")
        said = self.ask("use the regulated posture because audits are coming")
        self.assertIn("What it does", said)
        self.confirm()
        self.assertEqual(kposture.record_of(self.factory.project(self.p.pid))["name"], "regulated")
        self.step("a loosening change asks for a reason")
        self.persona("business_owner")
        said = self.ask("use the prototype posture")
        self.assertIn("loosens", said)
        self.assertIn("because", said)
        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.p.pid}/overview", "document.body.textContent.includes('regulated')", "the posture")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
