"""FR-HLT2-AC-10 in a real browser: Run every project's checks on Health, then Jobs lists the batch of Health checks
with one row per check, each linking to its Explain. Dark at 1440 px, light at 390 px; after every step no console
error, failed request or CSP violation, every control named, nothing wider than the screen. Written for the
integrator: not run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import HealthActsUiCase  # noqa: E402


class JobsChecksUiTest(HealthActsUiCase):
    def test_FR_HLT2_AC_10_jobs_lists_the_checks_batch_item_by_item(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("run every project's checks")
        self.open("#/health", "!!document.querySelector('[data-key=\"hl-run-every\"]')", "Run every project's checks")
        b.click('[data-key="hl-run-every"]', what="Run every project's checks")
        b.wait("!!document.querySelector('[data-key=\"hl-batch-jobs\"]')", "the batch started", timeout=60)
        self.step("Jobs shows it item by item")
        self.open("#/jobs", "document.body.textContent.includes('Health checks run again')", "the checks batch on Jobs")
        self.assertTrue(b.eval(f"!!document.querySelector('a[href*=\"/p/{self.shop.pid}/checks?explain=secrets\"]')"))
        self.step("light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.open("#/jobs", "document.body.textContent.includes('Health checks run again')", "narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
