"""The browser tests' base for readiness, a tab's own now vs should, a control's proof, the detected line, runs and
the ledger as figures, what Rihmasto understood per role, where a project lives, Cynefin and Start here's also line
(headless Chrome over the DevTools protocol, as tests/test_ui_drive.py; the integrator runs them).

Two plain projects as tests/test_hitl_ui.py makes them (Tool loans, Room bookings), signed in as a named person with
the persona a test picks. Each test walks dark at 1440 px, then light at 390 px, and after every step checks no
console error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped when
Chrome is not installed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON  # noqa: E402

INVENTORY = {"languages": [{"language": "Python", "files": 3}],
             "readme": {"file": "README.md", "first_paragraph": "Lends tools to members."},
             "test_command": {"detected": False}, "dockerfile": {"present": False}, "endpoints": {"scanned": False}}


class PruUiCase(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None
    PERSONA = "developer"
    UNDERSTOOD = False      # True: Tool loans was read from its inventory (What Rihmasto understood has a card)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.UNDERSTOOD:
            cls.project.write("inventory.json", INVENTORY)

    def sign_in(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in page")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{self.PERSONA}"]', what=f"the {self.PERSONA} persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def open_view(self, pid: str, view: str, selector: str, what: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/{view}"})
        b.wait(f"!!document.querySelector({json.dumps(selector)})", what)

    def text(self, selector: str) -> str:
        return str(self.browser.eval(f"(document.querySelector({json.dumps(selector)}) || {{}}).textContent || ''"))

    def drawer_open(self, what: str) -> None:
        self.browser.wait("!!(document.querySelector('#td-drawer') || {}).open", what)

    def drawer_closed(self) -> None:
        b = self.browser
        b.key("Escape", 27)
        b.wait("!(document.querySelector('#td-drawer') || {}).open", "the drawer closed")

    def light_and_narrow(self) -> None:
        self.theme("light", "Light")
        self.size(390, 844)


__all__ = ["INVENTORY", "PERSON", "PruUiCase"]
