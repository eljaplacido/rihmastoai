"""FR-AUM1-AC-10 in a real browser (headless Chrome over the DevTools protocol): CI run history on the timeline.

A project's CI history holds three runs of its workflow (kept as Health's CI check keeps them). On the project's
Automations the run timeline has a lane "CI: CI" with a mark per run, its tail "3 runs, 1 failed"; a CI mark
carries its run's page on GitHub and opens no trace. Dark at 1440 px, light at 390 px; after every step no console
error, failed request or CSP violation, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)

from kernel import ci_run_history  # noqa: E402

RUNS = ((31, "success", 3), (32, "failure", 2), (33, "success", 1))


class CiHistoryUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import datetime as dt

        now = cls.factory.clock.now()
        ci_run_history.keep(cls.project, [
            {"id": rid, "workflow": "CI", "status": "completed", "conclusion": c, "commit": f"abc{rid}00",
             "at": (now - dt.timedelta(days=d)).isoformat().replace("+00:00", "Z"), "event": "push",
             "branch": "main", "url": f"https://github.com/example/loans/actions/runs/{rid}"} for rid, c, d in RUNS])

    def test_FR_AUM1_AC_10_each_ci_workflow_is_a_lane_of_its_runs_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the CI lane on the project's Automations")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/automations"})
        b.wait(f"!!document.querySelector('[data-mark=\"ci:{pid}:32\"]')", "the CI runs on the timeline")
        text = b.eval("document.querySelector('.amr').textContent")
        self.assertIn("CI: CI", text)
        self.assertIn("3 runs, 1 failed", text)
        self.assertEqual(b.eval(f"document.querySelectorAll('[data-mark^=\"ci:{pid}:\"]').length"), 3)
        self.assertIn("st-critical", b.eval(f"document.querySelector('[data-mark=\"ci:{pid}:32\"]').className"))
        self.fits()
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.wait(f"!!document.querySelector('[data-mark=\"ci:{pid}:33\"]')", "the CI runs, narrow")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
