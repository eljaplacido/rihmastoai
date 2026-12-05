"""FR-WHR1-AC-7 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans is attached to a folder on this computer. Its Overview has "Where it lives" beside What this project is made
of: the folder with "on this computer", its origin and branches or "not read" with why, CI and deploys or that none
were read, the agent sessions with Open the Swarm, read only (no button writes). Dark at 1440 px, then light at
390 px; no console error, failed request or CSP violation, every control named, nothing wider than the screen.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from platform_fakes import orders_code  # noqa: E402
from pru_ui_base import PruUiCase  # noqa: E402

from kernel import project_origin  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402

CARD = '[data-id="where_lives"]'


class WhereLivesUiTest(PruUiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        patch = mock.patch.dict(os.environ, {ROOTS_ENV: str(cls.tmp)})
        patch.start()
        cls.addClassCleanup(patch.stop)
        folder = orders_code(cls.tmp / "tool-loans-code")
        cls.project.update_meta(source_kind="attached", attached={"repo": str(folder)})
        project_origin.clear_cache()

    def test_FR_WHR1_AC_7_where_it_lives_read_only_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the card, dark and wide")
        self.open_view(self.project.pid, "overview", CARD + " .wl-row", "Where it lives")
        card = self.text(CARD)
        self.assertIn("on this computer", card)
        self.assertIn("Origin:", card)
        self.assertIn("Agent sessions:", card)
        self.assertTrue(b.eval(f"!!document.querySelector('{CARD} a[href$=\"/swarm\"]')"))
        self.fits()
        self.step("light and narrow")
        self.light_and_narrow()
        self.open_view(self.project.pid, "overview", CARD + " .wl-row", "Where it lives")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
