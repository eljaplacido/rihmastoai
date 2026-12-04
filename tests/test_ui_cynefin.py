"""FR-CYN1 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans' Overview has the line "What kind of problem (advice only)": the rule's proposal with its reasons and
posture, no confirmation yet and the shadow measure not measured (it says how many confirmations it waits for).
Confirm keeps it, signed: the line names the person, and no card was made (proportional governance). Dark at 1440 px,
then light at 390 px; no console error, failed request or CSP violation, every control named, nothing too wide.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PERSON, PruUiCase  # noqa: E402

from kernel.canon import Canon  # noqa: E402


class CynefinUiTest(PruUiCase):
    def test_FR_CYN1_AC_2_the_proposal_confirmed_signed_and_no_card_asks_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        cards = len(Canon(self.factory.project(pid)).cards(state=None))
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the proposal, dark and wide")
        self.open_view(pid, "overview", '[data-panel="cynefin"] .cyn-line', "the Cynefin line")
        line = self.text('[data-panel="cynefin"]')
        self.assertIn("advice only", line)
        self.assertIn("Posture:", line)
        self.assertIn("not measured", line)
        self.assertIn("No person has confirmed it yet", line)
        self.fits()
        self.step("confirm, light and narrow")
        self.light_and_narrow()
        b.click('[data-key="cyn-confirm"]', what="Confirm")
        self.toast("Kept as", "the confirmation")
        b.wait(f"(document.querySelector('[data-key=\"cyn-last\"]') || {{}}).textContent.includes({json.dumps(PERSON)})",
               "the last confirmation names the person")
        self.assertEqual(len(Canon(self.factory.project(pid)).cards(state=None)), cards)   # no card asks for it
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
