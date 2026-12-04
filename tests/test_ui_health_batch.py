"""FR-HLT2-AC-10 in a real browser: Run all checks now on a project's Health tab, Run again on a cause's row and Run
every failing check again on the Health page each start one batch, shown inline as it runs and ending in the redrawn
page. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every
control named, nothing wider than the screen. Written for the integrator: not run by the builder (the per-check loop
of tests/test_ui_health_sweep.py is now this one request)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import HealthActsUiCase  # noqa: E402


class HealthBatchUiTest(HealthActsUiCase):
    def test_FR_HLT2_AC_10_checks_run_again_as_one_job(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("Run all checks now on the project")
        self.open(f"#/p/{self.shop.pid}/checks", "!!document.querySelector('[data-key=\"hl-run-all\"]')", "Run all")
        b.click('[data-key="hl-run-all"]', what="Run all checks now")
        b.wait("!!document.querySelector('[data-key=\"hl-batch-jobs\"]')", "the batch shown inline", timeout=60)
        b.wait("!document.querySelector('[data-key=\"hl-batch-jobs\"]') && !!document.querySelector('#hl-list')",
               "the project batch finished", timeout=60)
        self.step("Run again on a cause")
        self.open("#/health", "!!document.querySelector('[data-control=\"health_run_cause\"]')", "a cause's Run again")
        b.click('[data-key="hl-run-failing"]', what="Run every failing check again")
        b.wait("!!document.querySelector('[data-key=\"hl-batch-jobs\"]')", "the failing batch shown inline",
               timeout=60)
        b.wait("!document.querySelector('[data-key=\"hl-batch-jobs\"]') && !!document.querySelector('#hl-causes-h')",
               "the page redrawn", timeout=60)
        self.step("light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.open("#/health", "!!document.querySelector('[data-key=\"hl-run-every\"]')", "narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
