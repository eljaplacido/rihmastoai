"""FR-FIX1-AC-8 in a real browser (headless Chrome over the DevTools protocol): Dismiss everywhere.

A stand-in suggestion fits two projects and can be dismissed. On Projects, Rihma suggests shows "Dismiss everywhere"
beside Apply to all; the person presses it, sees the same project checklist with what the dismissal means, and
confirms: each project records its dismissal in the person's name and the toast says "2 dismissed". On one
project's Overview the same suggestion offers "Not now". Dark at 1440 px, light at 390 px; after every step no
console error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped when
Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from automations_fixes_fakes import AREA, dismissable  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import fixes  # noqa: E402


class FixesDismissUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        made = [dismissable([cls.project.pid, cls.other.pid])]
        fixes.register(AREA, lambda factory, project: made)

    @classmethod
    def tearDownClass(cls):
        fixes.unregister(AREA)
        super().tearDownClass()

    def test_FR_FIX1_AC_8_dismiss_everywhere_signed_once_dark_light_wide_narrow(self):
        b, p, other = self.browser, self.project, self.other
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("Not now on one project's Overview, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{p.pid}/overview"})
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx-dismiss:test-dismiss.tags\"]')",
               "Not now on the Overview")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"fx-dismiss:test-dismiss.tags\"]').textContent"
                                ".trim()"), "Not now")
        self.fits()
        self.step("Dismiss everywhere on Projects, dark and wide")
        self.size(1440, 1000)
        self.theme("dark", "Dark")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx-dismiss:test-dismiss.tags\"]')",
               "Dismiss everywhere")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"fx-dismiss:test-dismiss.tags\"]')"
                                ".getAttribute('data-control')"), "fixes_dismiss")
        b.click('[data-key="fx-dismiss:test-dismiss.tags"]', text="Dismiss everywhere", what="Dismiss everywhere")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-dismiss-confirm\"]')", "the confirmation")
        said = b.eval("document.querySelector('#modal').textContent")
        self.assertIn("not offered again on these projects", said)
        self.assertIn("set tags", said)
        b.click('[data-key="fx-dismiss-confirm"]', what="Dismiss")
        self.toast("2 dismissed", "the dismissal's outcome")
        for pid in (p.pid, other.pid):
            rec = self.factory.project(pid).ledger().of_kind("fix_dismissed")[-1]["event"]["payload"]
            self.assertEqual(rec["person"], PERSON)
        self.fits()
        self.check()
        self.step("Jobs lists the dismissal among the earlier batches, said as dismissed")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/jobs"})
        b.wait("!!document.querySelector('.bt-past li')", "the earlier batches")
        past = b.eval("document.querySelector('.bt-past').textContent")
        self.assertIn("fixes dismissed", past)
        self.assertIn("2 items dismissed", past)
        self.assertNotIn("2 items applied", past)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
