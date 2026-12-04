"""FR-AUM1-AC-13 in a real browser (headless Chrome over the DevTools protocol): the next planned runs.

A project has a daily automation set at 07:00. On Automations the run timeline runs a day past now: the automation's
lane has a hollow diamond right of the now rule ("next planned run", in the legend too), and pressing it opens the
automation, not a trace. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP
violation, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON  # noqa: E402

from kernel import automations as au  # noqa: E402
from kernel import automations_run as arun  # noqa: E402


class NextRunsUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.auto = au.add(cls.factory, {"name": "Daily look", "trigger": {"kind": "schedule", "daily": "07:00"},
                                        "action": {"kind": "watch", "what": "commits"},
                                        "scope": {"kind": "project", "projects": [cls.project.pid]}},
                          person=PERSON, persona="developer")
        arun.tick(cls.factory, arun.Tools())

    def test_FR_AUM1_AC_13_the_next_run_is_a_hollow_diamond_that_opens_its_automation_dark_light(self):
        b = self.browser
        lane = f"{self.auto['id']}@{self.project.pid}"
        mark = f"[data-mark=\"next:{lane}\"]"
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the next planned run on the timeline")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/automations"})
        b.wait(f"!!document.querySelector('{mark}')", "the next planned run")
        cls = b.eval(f"document.querySelector('{mark}').className")
        self.assertIn("tl-diamond", cls)
        self.assertIn("hollow", cls)
        self.assertIn("next planned run", b.eval("document.querySelector('.amr').textContent"))
        self.fits()
        self.step("it opens the automation")
        b.click(mark, what="the next planned run")
        b.wait(f"location.hash.includes('item={self.auto['id']}') && !!document.querySelector('#td-drawer[open]')",
               "the automation opened")
        b.eval("(() => { const d = document.querySelector('#td-drawer'); if (d && d.open) d.close(); return true; })()")
        b.wait("!document.querySelector('#td-drawer[open]')", "drawer closed")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/automations"})
        b.wait(f"!!document.querySelector('{mark}')", "the next planned run, narrow")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
