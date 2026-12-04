"""FR-UND1 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans was read from its inventory. On its Overview, What Rihmasto understood opens "Read it as" on the persona's
own lens (compliance: Security, compliance, privacy). The business tab shows the goal's impact: not measured, with how
to measure it (no goal or baseline yet), never 0. Dark at 1440 px, then light at 390 px; no console error, failed
request or CSP violation, every control named, nothing wider than the screen.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402


class UnderstoodLensUiTest(PruUiCase):
    PERSONA = "compliance"
    UNDERSTOOD = True

    def test_FR_UND1_AC_2_read_it_as_opens_on_the_persona_and_the_business_tab_says_the_impact_dark_light(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the persona's lens, dark and wide")
        self.open_view(pid, "overview", '[data-control="understood_lens"][data-lens="risk"]', "Read it as")
        self.assertEqual(b.eval("document.querySelector('[data-lens=\"risk\"]').getAttribute('aria-selected')"), "true")
        self.assertIn("Not assessed yet", self.text(".understood-lens .lens-body"))
        self.fits()
        self.step("the business tab, light and narrow")
        self.light_and_narrow()
        b.click('[data-key="ov-lens:biz"]', what="Goal and business impact")
        b.wait("!!document.querySelector('[data-lens-impact]')", "the goal's impact")
        impact = self.text("[data-lens-impact]")
        self.assertIn("Not measured", impact)
        self.assertNotIn(": 0", impact)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
