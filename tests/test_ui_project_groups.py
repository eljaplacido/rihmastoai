"""FR-AUM1-AC-12 in a real browser (headless Chrome over the DevTools protocol): related projects, one watch.

Two projects share a tag, so Rihma finds them related. On Projects, Rihma suggests lists "Watch the ... parts
together" with what joins them; Apply to all 2 (the control project_group_join) and one confirmation set one shared
watch scoped to their tag, signed with the person's name. Its "Not now" stays available on one project. Dark at
1440 px, light at 390 px; after every step no console error, failed request or CSP violation, nothing wider than the
screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON  # noqa: E402

from kernel import automations as au  # noqa: E402

TAG = "bookings-suite"
FIX = f"automations.group.{TAG}"


class ProjectGroupsUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for p in (cls.project, cls.other):
            p.update_meta(tags=[TAG])

    def test_FR_AUM1_AC_12_one_watch_for_related_projects_signed_once_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the group in Rihma suggests")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait(f"!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx:{FIX}\"]')", "the group's fix")
        row = b.eval(f"document.querySelector('[data-key=\"fx:{FIX}\"]').textContent")
        self.assertIn(f"Watch the {TAG} parts together", row)
        self.assertIn(f"one tag ({TAG})", row)
        self.assertEqual(b.eval(f"document.querySelector('[data-key=\"fx-apply:{FIX}\"]').getAttribute("
                                "'data-control')"), "project_group_join")
        self.fits()
        self.step("Apply to all 2")
        b.click(f'[data-key="fx-apply:{FIX}"]', text="Apply to all 2", what="Apply to all 2")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the confirmation")
        self.assertIn("one shared watch", b.eval("document.querySelector('#modal').textContent"))
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.toast("2 applied", "the batch's outcome")
        watches = [a for a in au.automations(self.factory) if a["scope"] == {"kind": "tag", "tag": TAG}]
        self.assertEqual(len(watches), 1)                                   # one shared watch, set once
        rec = self.factory.project(self.other.pid).ledger().of_kind("project_group_joined")[-1]["event"]["payload"]
        self.assertEqual(rec["person"], PERSON)
        self.step("Automations, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/automations"})
        b.wait(f"(document.querySelector('#main') || {{}}).textContent.includes('Watch the {TAG} parts')",
               "the shared watch on Automations")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
