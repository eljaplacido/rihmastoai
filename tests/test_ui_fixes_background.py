"""FR-FIX1-AC-7 in a real browser (headless Chrome over the DevTools protocol): a batch of fixes runs on Jobs.

Two projects lack what a stand-in area's fix sets. On Projects a person presses Apply to all and confirms: the dialog
closes at once, one live line in the status region names the batch and links to Jobs, and when the batch ends the
toast says its outcome in its own numbers; both projects are fixed, each signed with the person's name, and Jobs
lists the batch. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP
violation, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from fixes_fakes import AREA, tags_fix  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import fixes  # noqa: E402


class FixesBackgroundUiTest(test_hitl_ui.LoopUiTest):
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

    def test_FR_FIX1_AC_7_apply_to_all_runs_on_jobs_and_says_its_outcome_dark_light_wide_narrow(self):
        b, p, other = self.browser, self.project, self.other
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("Apply to all from Rihma suggests")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx:test-area.tags\"]')", "Rihma suggests")
        b.click('[data-key="fx-apply:test-area.tags"]', text="Apply to all 2", what="Apply to all 2")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the confirmation")
        self.assertIn("It runs on Jobs while you go on", b.eval("document.querySelector('#modal').textContent"))
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.step("the batch is followed, then says how it ended")
        b.wait("!!document.querySelector('[data-key=\"fx-live\"]') || (document.querySelector('#status') || {})"
               ".textContent.includes('2 applied')", "the live line or its outcome")
        self.toast("2 applied", "the batch's outcome")
        self.fits()
        for pid in (p.pid, other.pid):
            self.assertEqual(self.factory.project(pid).meta.get("tags"), ["fixed-by-rihma"])
            rec = self.factory.project(pid).ledger().of_kind("fix_applied")[-1]["event"]["payload"]
            self.assertEqual(rec["person"], PERSON)
        self.step("Jobs lists the batch, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/jobs"})
        b.wait("(document.querySelector('#main') || {}).textContent.includes('Applying the suggested fixes')",
               "the batch on Jobs")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
