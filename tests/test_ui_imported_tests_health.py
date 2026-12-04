"""FR-HLT2-AC-10 in a real browser: a JUnit file imported on the project's own sources (Import results) says
Health's verdict, and the Health tab's tests check reads it, its Explain naming the machine and when the results
were produced. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. Written for the integrator: not run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import DRAWER, WHO, HealthActsUiCase  # noqa: E402

from kernel import native_tests  # noqa: E402

JUNIT = ('<?xml version="1.0"?><testsuite name="gate" tests="2" failures="0"><testcase classname="e" name="a"/>'
         '<testcase classname="e" name="b"/></testsuite>')


class ImportedTestsUiTest(HealthActsUiCase):
    def fill(self) -> None:
        super().fill()
        native_tests.import_results(self.shop, JUNIT, fmt="junit", machine="build-host-1",
                                    produced_at="2026-12-01T03:00:00Z", **WHO)

    def test_FR_HLT2_AC_10_imported_results_reach_healths_tests_check(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the tests check reads the imported results")
        self.explain("tests", '[data-key="hx-imported"]', "Imported results in Explain")
        said = self.text(f'{DRAWER} [data-key="hx-imported"]')
        self.assertIn("build-host-1", said)
        self.step("light and narrow")
        b.key("Escape", 27)
        self.theme("light", "Light")
        self.narrow()
        self.explain("tests", '[data-key="hx-imported"]', "again, narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
