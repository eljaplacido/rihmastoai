"""FR-TAB1 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans' Questions tab starts with "Questions now against what it should be": its strip with the target said and
where it is set; a cell opens the drill drawer (why, its records, Ask Rihma). Overview has no such strip (its own
view says how it stands). Spec & contract with no contract yet says not applicable or not measured, never 0. Dark at
1440 px, then light at 390 px; no console error, failed request or CSP violation, every control named.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402

STRIP = '[data-control="tab_compare"] .nvs-strip'


class TabCompareUiTest(PruUiCase):
    def test_FR_TAB1_AC_1_a_record_tab_shows_its_own_now_vs_should_and_drills_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("Questions, dark and wide")
        self.open_view(pid, "questions", STRIP, "the Questions strip")
        self.assertIn("Target:", self.text('[data-key="tc-target"]'))
        b.click('[data-control="tab_compare"] .nvs-cell', what="the first cell")
        self.drawer_open("the cell's drawer")
        self.assertIn("Ask Rihma why", self.text("#td-drawer"))
        self.drawer_closed()
        self.fits()
        self.step("Overview has no tab strip")
        self.open_view(pid, "overview", '[data-id="readiness"]', "the Overview")
        self.assertFalse(b.eval("!!document.querySelector('[data-control=\"tab_compare\"]')"))
        self.step("Spec & contract, light and narrow")
        self.light_and_narrow()
        self.open_view(pid, "spec", STRIP, "the Spec strip")
        strip = self.text('[data-control="tab_compare"]')
        self.assertNotIn("0 of 0", strip)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
