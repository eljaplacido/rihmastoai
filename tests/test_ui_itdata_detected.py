"""FR-ITD1-AC-10 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans' code (a part, read where it is) connects to a database and a cache its plan does not declare: its
Integrations and data view starts with one line, "Detected in the code: N · declared: M · K not declared", and Show the
rows moves to What the code connects to. Room bookings has no folder here: its line says not measured with why, never
0. Dark at 1440 px, then light at 390 px; no console error, failed request or CSP violation, nothing too wide.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from platform_fakes import attach, orders_code  # noqa: E402
from pru_ui_base import PruUiCase  # noqa: E402

from kernel.source_guard import ROOTS_ENV  # noqa: E402


class DetectedLineUiTest(PruUiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        patch = mock.patch.dict(os.environ, {ROOTS_ENV: str(cls.tmp)})
        patch.start()
        cls.addClassCleanup(patch.stop)
        attach(cls.project, orders_code(cls.tmp / "orders-code"))

    def test_FR_ITD1_AC_10_the_detected_line_and_not_measured_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the line, dark and wide")
        self.open_view(self.project.pid, "itdata", '[data-control="itdata_detected"] [data-key="itd-summary"]',
                       "the detected line")
        line = self.text('[data-control="itdata_detected"] [data-key="itd-summary"]')
        self.assertIn("Detected in the code:", line)
        self.assertIn("not declared", line)
        b.click('[data-key="itd-unfold"]', what="Show the rows")
        self.fits()
        self.step("no folder here, light and narrow")
        self.light_and_narrow()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#grid')", "Home")
        self.open_view(self.other.pid, "itdata", '[data-control="itdata_detected"] [data-key="itd-summary"]',
                       "the detected line")
        line = self.text('[data-control="itdata_detected"]')
        self.assertIn("not measured", line)
        self.assertNotIn("Detected in the code: 0", line)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
