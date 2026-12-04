"""FR-HLT2-AC-10 in a real browser: on the secret scan's Explain a developer confirms the fixture file real (its
rotation card is listed under Rotations), leaves the folder out of the scan with why (listed with the name and the
why), and reads it again. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Written for the integrator: not run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import DRAWER, HealthActsUiCase, q  # noqa: E402


class SecretRotationUiTest(HealthActsUiCase):
    def test_FR_HLT2_AC_10_confirm_real_starts_a_rotation_and_a_path_is_left_out_with_why(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("confirm the hit real")
        self.explain("secrets", ".hx-pick", "the secret scan's hits")
        if not b.eval(f"document.querySelector('{DRAWER} .hx-pick').checked"):
            b.click(f"{DRAWER} .hx-pick", what="the fixture file's tick")
        self.press('[data-key="hx-real"]', "Confirm ticked real")
        b.wait(f"!!document.querySelector('{DRAWER} [data-key=\"hx-rotations\"] li')", "the rotation listed", timeout=40)
        self.assertIn("fixtures/keys.py", self.text(f'{DRAWER} [data-key="hx-rotations"]'))
        self.assertIn("C-", self.text(f'{DRAWER} [data-key="hx-rotations"]'))
        self.step("leave the folder out with why")
        b.eval(f"document.querySelector('#hx-excl-path').value = {q('fixtures/')}; true")
        b.eval(f"document.querySelector('#hx-excl-why').value = {q('made-up keys for the tests')}; true")
        self.press('[data-key="hx-excl-add"]', "Leave out of the scan")
        b.wait(f"!!document.querySelector('{DRAWER} [data-key^=\"hx-excl:\"]')", "the path listed", timeout=40)
        self.assertIn("made-up keys for the tests", self.text(f'{DRAWER} [data-key="hx-excluded"]'))
        self.step("read it again, light and narrow")
        b.eval("document.querySelector('#td-drawer')?.close(); true")
        self.theme("light", "Light")
        self.narrow()
        self.explain("secrets", '[data-key^="hx-unexcl:"]', "Read it again")
        self.press('[data-key^="hx-unexcl:"]', "Read it again")
        b.wait(f"!document.querySelector('{DRAWER} [data-key^=\"hx-excl:\"]')", "nothing left out", timeout=40)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
