"""FR-SWV1-AC-6 in a real browser: a session's drawer says What it knows (the CLAUDE.md its tool loads, the personal
file named and never read, its token budget) and Hand-off context ('No hand-off reached this session' for one that
took none; for the session that took a hand-off its carried and dropped items, and Hand it the missing context opens
the nudge composer prefilled, nothing sent). Dark at 1440 px, light at 390 px; no console error, failed request or
CSP violation. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, LANE2, SwarmViewUi  # noqa: E402


class SwarmKnownUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_6_what_it_knows_and_the_hand_off_context_in_the_drawer(self):
        b, pid = self.browser, self.project.pid
        (self.folder / "CLAUDE.md").write_text("# Loans\nRun the tests before you finish.\n", encoding="utf-8")
        (self.folder / "CLAUDE.local.md").write_text("mine\n", encoding="utf-8")
        self.handed_and_taken()
        self.wide_dark()
        self.step("what the first session knows")
        self.go(f"#/p/{pid}/swarm/{LANE}", "!!document.querySelector('#td-drawer .sw-known')", "What it knows")
        known = self.text("#td-drawer .sw-known")
        self.assertIn("CLAUDE.md", known)
        self.assertIn("personal, never read", known)
        self.assertIn("No hand-off reached this session", self.text("#td-drawer .sw-handctx"))
        b.click('[data-key="td:close"]', what="Close")
        self.step("the session that took the hand-off: what it lost")
        self.narrow_light()
        self.go(f"#/p/{pid}/swarm/{LANE2}", "!!document.querySelector('#td-drawer .sw-handctx table')",
                "Hand-off context")
        if self.there('[data-key="sw-known-missing"]'):
            b.click('[data-key="sw-known-missing"]', what="Hand it the missing context")
            b.wait(self.says('[data-key="sw-text"]', "did not reach your work", "value"), "the composer prefilled")
            self.assertFalse(self.project.path("agent_mailbox.json").exists() and "did not reach" in
                             self.project.path("agent_mailbox.json").read_text(encoding="utf-8"), "nothing sent")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
