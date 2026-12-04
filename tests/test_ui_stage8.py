"""FR-STG8-AC-10 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A project in production whose release passed a production probe: as operations, dark at 1440 px, the stepper says
stage 7 of 8; the Maintain view reads its health (incidents, updates, changes, the release's evidence) and Move to
maintain moves it to stage 8, signed; Ask Rihma "how is it in service" answers in maintain and evolve; a text is
checked against the records; light at 390 px, Retire asks for a reason and a confirm, then archives it and opens the
projects. After every step no console error, failed request or CSP violation, every control named, nothing wider
than the screen. Skipped without Chrome. Written to run on a machine with Chrome; not run by the builder.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from smc_fakes import in_service  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import project_archive  # noqa: E402

MNT = "document.querySelector('.mnt-view')"


class Stage8UiTest(ParityUiCase):
    def home(self, factory):
        self.p = factory.new_project("Loans desk", mode="assume", maturity="production")
        in_service(self.p, release=2, probe="passed")

    def test_FR_STG8_AC_10_stepper_maintain_view_move_ask_claim_and_retire_in_chrome(self):
        b, pid = self.browser, self.p.pid
        self.step("sign in as operations, dark, 1440: eight stages")
        self.sign_in("operations")
        self.theme("dark", "Dark")
        self.open(f"#/p/{pid}/overview", "!!document.querySelector('ol.stepper')", "the stepper")
        self.assertEqual(b.eval("document.querySelector('ol.stepper').getAttribute('aria-label')"), "Stages: 7 of 8")
        self.assertEqual(b.eval("document.querySelectorAll('ol.stepper > li').length"), 8)
        self.step("the Maintain view reads its health")
        self.open(f"#/p/{pid}/maintain", "!!document.querySelector('[data-control=\"maintain_health\"]')",
                  "the Maintain view")
        said = b.eval(f"{MNT}.textContent")
        self.assertIn("At stage 7", said)
        self.assertIn("its evidence holds", said)
        self.assertIn("Incidents open", said)
        b.wait("!!document.querySelector('[data-control=\"maintain_effect\"] .chip')", "the effect's rung")
        self.check()
        self.step("Move to maintain, signed")
        b.click('[data-key="mnt:enter"]', what="Move to maintain")
        b.wait(f"{MNT}.textContent.includes('In maintain and evolve (stage 8)')", "stage 8")
        self.assertEqual(self.factory.project(pid).meta["stage"], 8)
        moved = self.records(self.p, "stage_changed")[-1]
        self.assertEqual((moved["to"], moved["by"], moved["persona"]), (8, "person", "operations"))
        self.step("Ask Rihma: how is it in service")
        said = self.ask("how is it in service?")
        self.assertIn("maintain and evolve (stage 8)", said)
        b.eval("document.querySelector('#as-close')?.click(); true")
        self.step("a text checked against the records")
        b.type("#mnt-claim", "The fix improved uptime by 37 %.")
        b.click('[data-key="mnt:claim-go"]', what="Check against the records")
        b.wait("(document.querySelector('.mnt-claim-out') || {}).textContent?.includes('does not keep')",
               "the claim check's verdict")
        self.check()
        self.step("light, 390: Retire asks for a reason, then archives it")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{pid}/maintain", "!!document.querySelector('[data-key=\"mnt:retire\"]')", "Retire")
        self.persona("business_owner")
        b.click('[data-key="mnt:retire"]', what="Retire the project")
        b.wait("!!document.querySelector('#mnt-retire-reason')", "the reason field")
        b.click('[data-key="mnt:retire-confirm"]', what="Retire it, with no reason")
        b.wait("document.activeElement && document.activeElement.id === 'mnt-retire-reason'", "asked for a reason")
        self.assertFalse(project_archive.is_archived(self.factory.project(pid)))
        b.type("#mnt-retire-reason", "replaced by the new desk")
        b.click('[data-key="mnt:retire-confirm"]', what="Retire it")
        b.wait("location.hash === '#/projects'", "the projects")
        self.assertTrue(project_archive.is_archived(self.factory.project(pid)))
        self.assertEqual(self.records(self.p, "project_retired")[-1]["reason"], "replaced by the new desk")
        self.check()
        self.step("done")


if __name__ == "__main__":
    unittest.main()
