"""FR-AUM1-AC-14 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

On the fixture home of tests/automation_fixture.py, with a command run's output kept (masked) and a CI run in Loans'
history: the automation run's trace drawer shows its Output section with the masked lines and Copy the output; a CI
run's mark on the timeline opens its trace (no longer a new tab) with the event, the commit and Open the run on
GitHub; the pre-commit hook's trace says its runs are inferred and offers Copy the folder's path. Dark and light,
1440 and 390 wide; after every step no console error, failed request or CSP violation and nothing wider than the
screen. Skipped without Chrome or git. Never run by the builder: the integrator runs it.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_automation_map as mapped  # noqa: E402  (a module: its own test class is not run from here)

from kernel import automation_map as amap  # noqa: E402
from kernel import ci_run_history as hist  # noqa: E402
from kernel import run_output  # noqa: E402

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"      # made up, in pieces
URL = "https://github.com/example/loans/actions/runs/4711"


class RunTraceOutputUiTest(unittest.TestCase):
    UI = mapped.AutomationMapUiTest
    setUpClass = classmethod(UI.setUpClass.__func__)
    setUp, open, drawer, close_drawer = UI.setUp, UI.open, UI.drawer, UI.close_drawer
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    def seed(self) -> None:
        run_output.keep(self.factory, self.w["run"], ["$ pytest: failed", f"token={TOKEN}", "1 failed, 3 passed"])
        at = self.factory.clock.stamp()
        hist.keep(self.w["loans"], [{"id": 4711, "name": "CI", "workflow": "CI", "status": "completed",
                                     "conclusion": "failure", "commit": "abc1234", "at": at, "event": "push",
                                     "branch": "main", "url": URL}])
        amap.clear_cache()

    def test_FR_AUM1_AC_14_a_runs_output_a_ci_run_and_a_hook_are_traced_in_chrome(self):
        b = self.browser
        self.seed()
        self.step("sign in as a developer")
        self.sign_in("developer")
        pid = self.w["loans"].pid
        self.step("an automation run's output")
        self.open(f"#/p/{pid}/automations?run={self.w['run']}", "!!document.querySelector('#td-drawer')",
                  "the run's trace drawer")
        self.drawer("Output", "the Output section")
        text = b.eval("document.querySelector('#td-drawer .amt-out').textContent")
        self.assertIn("1 failed, 3 passed", text)
        self.assertNotIn(TOKEN, text)
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"amt-copy:{self.w['run']}\"]')"))
        self.close_drawer()
        self.check()
        self.step("a CI run's mark opens its trace")
        self.open(f"#/p/{pid}/automations?run=ci:{pid}:4711", "!!document.querySelector('#td-drawer')",
                  "the CI run's trace")
        self.drawer("What fired it: push on main", "the CI run's steps")
        self.assertTrue(b.eval("!!document.querySelector('#td-drawer [data-control=\"automations_trace_github\"]')"))
        self.close_drawer()
        self.check()
        self.step("the pre-commit hook's trace")
        self.open(f"#/p/{pid}/automations?run={pid}:hook:main:pre-commit", "!!document.querySelector('#td-drawer')",
                  "the hook's trace")
        self.drawer("What fires it", "the hook's steps")
        self.assertTrue(b.eval("!!document.querySelector('#td-drawer [data-control=\"automations_trace_folder\"]')"))
        self.close_drawer()
        for scheme, label in (("dark", "Dark"), ("light", "Light")):
            self.theme(scheme, label)
            self.check()
        self.step("a phone")
        self.narrow()
        self.open(f"#/p/{pid}/automations?run={self.w['run']}", "!!document.querySelector('#td-drawer')",
                  "the run's trace at 390px")
        self.drawer("Output", "the Output section at 390px")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0)
        self.check()


if __name__ == "__main__":
    unittest.main()
