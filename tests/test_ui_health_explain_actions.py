"""FR-HLT2-AC-10 in a real browser: Explain's What the scan read offers Leave this folder out per folder (a why,
then Confirm), each file has Open in VS Code with the file's line, and Cursor chosen once on this computer changes
the link. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every
control named, nothing wider than the screen. Written for the integrator: not run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import DRAWER, HealthActsUiCase, q  # noqa: E402


class ExplainActionsUiTest(HealthActsUiCase):
    def test_FR_HLT2_AC_10_open_in_ide_and_a_folder_left_out_from_explain(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("each file opens in the IDE at its line")
        self.explain("secrets", '[data-control="health_open_ide"]', "Open in VS Code")
        href = b.eval(f"document.querySelector('{DRAWER} [data-control=\"health_open_ide\"]').getAttribute('href')")
        self.assertTrue(href.startswith("vscode://file/") and href.endswith("keys.py:3"), href)
        b.eval("const s = document.querySelector('#hx-ide-choice'); s.value = 'cursor';"
               " s.dispatchEvent(new Event('change')); true")
        b.wait(f"(document.querySelector('{DRAWER} [data-control=\"health_open_ide\"]') || {{}}).href"
               " && document.querySelector('" + DRAWER + " [data-control=\"health_open_ide\"]').href.startsWith('cursor:')",
               "Open in Cursor", timeout=40)
        self.step("leave a folder out with why")
        b.wait(f"!!document.querySelector('{DRAWER} [data-key^=\"hx-leave:\"]')", "Leave this folder out", timeout=40)
        self.press('[data-key^="hx-leave:"]', "Leave this folder out")
        b.eval(f"document.querySelector('{DRAWER} .hx-cov-why').value = {q('vendored code')}; true")
        self.press('[data-key^="hx-leave-ok:"]', "Confirm")
        b.wait(f"!!document.querySelector('{DRAWER} [data-key^=\"hx-excl:\"]')", "the folder listed", timeout=40)
        self.step("light and narrow")
        b.eval("document.querySelector('#td-drawer')?.close(); true")
        self.theme("light", "Light")
        self.narrow()
        self.explain("secrets", '[data-control="health_open_ide"]', "again, narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
