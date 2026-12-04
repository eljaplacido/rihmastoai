"""FR-LND1-AC-10 in a real browser (headless Chrome over the DevTools protocol): who holds each task.

The running Claude Code session (a fixture agent home) is titled after T-002, so it holds T-002: the task's row says
held by it with a link to its Swarm lane, and the lane's drawer lists T-002 under Tasks it holds. A person starts
T-001 from its panel: its row says held by that person. T-003 says nobody holds it. The Console lists Who holds what.
Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen. Written for the integrator to run; skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import PERSON  # noqa: E402
from ui_delivery_base import LANE, DeliveryUiBase, has  # noqa: E402


class TaskHolderUiTest(DeliveryUiBase):
    TITLE = "Work on T-002: show the tax"

    def tasks(self) -> None:
        self.go(f"#/p/{self.project.pid}/tasks", "!!document.querySelector('[data-key=\"tc-open:T-002\"]')", "Tasks")

    def test_FR_LND1_AC_10_who_holds_each_task_on_tasks_the_console_and_the_lane_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("the session holds T-002, with its lane, dark and wide")
        self.tasks()
        b.wait(f"!!document.querySelector('a.td-holder[href$=\"/swarm/{LANE}\"]')", "held by the session, its lane")
        self.assertIn("nobody holds it", b.eval("document.body.textContent"))
        self.fits()
        self.step("a person starts T-001")
        self.open_task("T-001")
        b.click('[data-key="td-start"]', what="Start it")
        b.wait(has(".td-holder-line", "Held by " + PERSON), "held by the person on the panel")
        self.step("the lane's drawer lists the tasks it holds")
        self.open_swarm()
        b.click(f'[data-key="sw-open:{LANE}"]', what="the session")
        b.wait("!!document.querySelector('[data-key=\"sw-held:T-002\"]')", "T-002 under Tasks it holds")
        b.click('[data-key="td:close"]', what="Close")
        self.step("the Console's Who holds what, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.go(f"#/p/{self.project.pid}/console", "!!document.querySelector('[data-key=\"con-held:T-002\"]')",
                "Who holds what")
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"con-held:T-001\"]')"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
