"""FR-BIZ1-AC-12 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

On Tool loans' Evidence each control's name is a button. ai-act:art14 opens the drill drawer: its status chip (never
"compliant"), What proves it, What is missing with its step, and Ask Rihma. Escape closes it and the focus goes back
to the button. ai-act:art50 says it is not evidenced by the factory, with where a person records it. Dark at 1440 px,
then light at 390 px; no console error, failed request or CSP violation, every control named, nothing too wide.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402

PROOF = "!!document.querySelector('#td-drawer [data-key=\"evd-missing\"], #td-drawer [data-key=\"evd-records\"]')"


class EvidenceDrillUiTest(PruUiCase):
    PERSONA = "compliance"

    def test_FR_BIZ1_AC_12_a_control_opens_what_proves_it_and_what_is_missing_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("art14's proof, dark and wide")
        self.open_view(pid, "evidence", '[data-key="ev-control:ai-act:art14"]', "the art14 control button")
        b.click('[data-key="ev-control:ai-act:art14"]', what="ai-act:art14")
        self.drawer_open("the drill drawer")
        b.wait(PROOF, "what proves it, or what is missing")
        text = self.text("#td-drawer")
        self.assertNotIn(" compliant", text.lower())
        self.assertIn("What proves it", text)
        self.fits()
        self.drawer_closed()
        self.assertIn("ev-control:ai-act:art14", b.eval("document.activeElement.dataset.key || ''"))
        self.step("art50, light and narrow")
        self.light_and_narrow()
        b.click('[data-key="ev-control:ai-act:art50"]', what="ai-act:art50")
        self.drawer_open("the drill drawer")
        b.wait("!!document.querySelector('#td-drawer [data-key=\"evd-missing\"]')", "what is missing")
        self.assertIn("not evidenced by the factory", self.text("#td-drawer"))
        self.fits()
        self.drawer_closed()
        self.check()


if __name__ == "__main__":
    unittest.main()
