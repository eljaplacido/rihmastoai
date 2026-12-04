"""The browser tests' common ground for the insights-capacity group (FR-INS2-AC-8..10, FR-FIX1-AC-9, FR-STA1-AC-15,
FR-JDG1, FR-F1, FR-QTA1): the Insights lens fixture home (a small game adopted from a local repository and a project
built here with no code, tests/insights_lens_fixture.py) served by a real cockpit, signed in as a named person with a
chosen persona. The lens test's own test is not run again from here.

Written for the integrator; never run by the building wave (it starts Chrome).
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_insights_lens as lens_ui  # noqa: E402  (imported as a module so its own test is not collected twice)

PERSON = lens_ui.PERSON


class CapacityUiCase(lens_ui.InsightsLensUiTest):
    test_FR_INS2_AC_6_lenses_answer_every_project_drill_to_records_record_a_play_test_and_set_it_up = None

    def sign_in(self, persona: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done")

    def narrow(self) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1,
                                                                "mobile": True})
        time.sleep(0.2)

    def text(self, selector: str) -> str:
        return self.browser.eval(f"(() => {{ const x = document.querySelector({selector!r});"
                                 " return x ? x.innerText : ''; })()")
