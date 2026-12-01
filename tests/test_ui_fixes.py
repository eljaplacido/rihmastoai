"""FR-FIX1 in a real browser (headless Chrome over the DevTools protocol): Rihma suggests, Apply to all.

Two projects lack what a stand-in area's fix sets (their tags). On Projects, Rihma suggests lists it with its impact
and evidence; a person presses Apply to all, leaves one project out in the confirmation and applies: the other is
fixed through its own route and signed with their name, the one left out is untouched. The project's Overview shows
the same panel for that project alone. Dark at 1440 px, light at 390 px; after every step no console error, failed
request or CSP violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from fixes_fakes import AREA, tags_fix  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import fixes  # noqa: E402


class FixesUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        made = [tags_fix([cls.project.pid, cls.other.pid], priority="P1")]
        fixes.register(AREA, lambda factory, project: made)

    @classmethod
    def tearDownClass(cls):
        fixes.unregister(AREA)
        super().tearDownClass()

    def test_FR_FIX1_AC_4_apply_to_all_with_one_project_left_out_in_chrome_dark_light_wide_narrow(self):
        b, p, other = self.browser, self.project, self.other
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("Rihma suggests on Projects, dark and wide")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx:test-area.tags\"]')", "Rihma suggests")
        said = b.eval("document.querySelector('.fx-panel').textContent")
        self.assertIn("P1, a real failure, on 2 projects", said)
        self.assertIn("2 project(s) have no tag", said)
        self.fits()
        self.step("Apply to all, one project left out")
        b.click('[data-key="fx-apply:test-area.tags"]', text="Apply to all 2", what="Apply to all 2")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-pick:" + other.pid + "\"]')", "the confirmation")
        b.click(f'[data-key="fx-pick:{other.pid}"]', what="leave Room bookings out")
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.toast("1 applied", "the batch said")
        self.assertEqual(self.factory.project(p.pid).meta.get("tags"), ["fixed-by-rihma"])
        self.assertFalse(self.factory.project(other.pid).meta.get("tags"))
        rec = self.factory.project(p.pid).ledger().of_kind("fix_applied")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["fix"]), (PERSON, "test-area.tags"))
        self.step("the project's own fixes on its Overview, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{other.pid}/overview"})
        b.wait("[...document.querySelectorAll('.fx-panel:not([hidden])')].some((x) => x.textContent.includes("
               "'for this project') && !!x.querySelector('[data-key=\"fx-apply:test-area.tags\"]'))",
               "Rihma suggests on the Overview, for this project")
        self.assertNotIn("Apply to all", b.eval("document.querySelector('#main .fx-panel').textContent"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
