"""FR-HLT2-AC-10 in a real browser: a failing secret scan's Explain has Hand to a coding agent; it opens the hand-off
with the failing check named and the brief's own section (the failing check, why, where, the fix, how to verify).
Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen. Written for the integrator: not run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import HealthActsUiCase  # noqa: E402


class HealthHandoffUiTest(HealthActsUiCase):
    def test_FR_HLT2_AC_10_hand_a_failing_check_to_a_coding_agent(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("Explain offers the hand-off")
        self.explain("secrets", '[data-key="td:hx-handoff"]', "Hand to a coding agent")
        self.press('[data-key="td:hx-handoff"]', "Hand to a coding agent")
        b.wait("(document.querySelector('#ho-brief') || {}).textContent"
               " && document.querySelector('#ho-brief').textContent.includes('## How to verify')", "the check's section",
               timeout=40)
        self.assertIn("For the failing check secrets", self.text("#ho-check"))
        self.assertIn("## Where", self.text("#ho-brief"))
        self.step("light and narrow")
        b.key("Escape", 27)
        b.eval("document.querySelector('#td-drawer')?.close(); true")
        self.theme("light", "Light")
        self.narrow()
        self.explain("secrets", '[data-key="td:hx-handoff"]', "again, narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
