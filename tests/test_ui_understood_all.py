"""FR-UND1 and FR-ASK1-AC-41 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

The Projects page has "What Rihmasto understood, for security, compliance and privacy" for a compliance person: Tool
loans (understood from its inventory) says it is not assessed yet, with Open to its Assessment; Room bookings, never
read, comes last and says not understood yet. Dark at 1440 px, then light at 390 px; no console error, failed request
or CSP violation, every control named, nothing wider than the screen.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402


class UnderstoodAllUiTest(PruUiCase):
    PERSONA = "compliance"
    UNDERSTOOD = True

    def test_FR_UND1_AC_1_projects_page_reads_each_project_in_the_role_lens_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the card, dark and wide")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait("document.querySelectorAll('[data-panel=\"understood_all\"] .ua-row').length === 2", "two projects")
        card = self.text('[data-panel="understood_all"]')
        self.assertIn("for security, compliance and privacy", card)
        self.assertIn("not assessed yet", card)
        self.assertIn("not understood yet", card)
        first = b.eval("document.querySelector('[data-panel=\"understood_all\"] .ua-row').dataset.project")
        self.assertEqual(first, self.project.pid)
        self.fits()
        self.step("light and narrow, Open")
        self.light_and_narrow()
        b.click(f'[data-key="ua-open:{self.project.pid}"]', what="Open")
        b.wait(f"location.hash.startsWith('#/p/{self.project.pid}/assessment')", "the project's Assessment")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
