"""Open the cockpit from another device in a real browser (FR-RMT1): headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py drives it. Fixtures are invented; the address test's network is a stand-in on the server.

A person working alone opens Settings > Open from another device: links point at this machine only, the next step is
"Your own devices" with its commands. They save an https address (signed), the step becomes "Restart needed", and Test
says the address opens this cockpit. The card fits dark and light at 1440 and 390 pixels with nothing scrolling
sideways, and no step leaves a console error, a failed request or a CSP violation. ``RIHMA_UI_SHOTS=<folder>`` keeps a
screenshot per step; ``RIHMA_REACH_UI_PORT`` fixes the cockpit's port.
"""

import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from settings_ui_case import SettingsUiCase  # noqa: E402

from kernel import cockpit_address as address  # noqa: E402

FRONT = "https://cockpit.example.test"
READY = "!!document.querySelector('#set-reach-h') && !!document.querySelector('.ra-steps')"
RESULT = "[data-key=ra-test-result]"


class _Page(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _opens_cockpit(req, timeout):
    return _Page(b"<html><title>Rihmasto cockpit</title></html>")


class UiRemoteAccessTest(SettingsUiCase):
    SHOT_PREFIX = "remote-access"
    PORT_ENV = "RIHMA_REACH_UI_PORT"

    def before_server(self) -> None:
        self.factory.new_project("Demo", mode="mixed", maturity="demo")   # not a first run: no welcome dialog

    def with_server(self) -> None:
        self.server.address_opener = _opens_cockpit
        address.served(None, None)
        self.addCleanup(address.served, None, None)

    def test_FR_RMT1_AC_7_a_person_saves_and_tests_the_address_others_use_in_chrome(self):
        b = self.browser
        self.step("the card")
        self.sign_in("developer")
        self.go("#/settings", READY + " && !!document.querySelector('[data-key=ra-now]')", "Open from another device")
        now = b.eval("document.querySelector('[data-key=ra-now]').textContent")
        self.assertIn("127.0.0.1", now)
        self.assertIn("Loopback only", now)
        self.assertEqual(b.eval("document.querySelector('.ra-next').dataset.step"), "devices")
        self.assertIn("tailscale serve", b.eval("document.querySelector('.ra-next').textContent"))
        self.step("save")
        b.type("#ra-url", FRONT)
        b.click('[data-key="ra-save"]', what="Save the address")
        b.wait(f"document.querySelector('[data-key=ra-now]').textContent.includes({json.dumps(FRONT)})",
               "links point at the saved address")
        self.assertEqual(address.stored(self.factory), FRONT)
        self.assertEqual(b.eval("document.querySelector('[data-step=devices]').dataset.state"), "restart")
        self.step("test")
        b.click('[data-key="ra-test"]', what="Test")
        said = b.wait(f"(document.querySelector('{RESULT}') || {{}}).textContent.includes('opens this cockpit')"
                      f" && document.querySelector('{RESULT}').textContent", "the test result")
        self.assertIn(FRONT, said)
        self.fits_everywhere(READY, "Open from another device")
        self.check()


if __name__ == "__main__":
    unittest.main()
