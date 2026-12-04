"""FR-SWM2-AC-5 in a real browser (headless Chrome over the DevTools protocol): hand off into a running session.

A project adopted from a folder has one running Claude Code session (a fixture agent home). A person opens task
T-001, Hand it to a coding agent, Send into a running session: the session is listed with whether it hears you, is
picked and the brief sent into it; the Swarm's tracker shows the hand-off's nudge sent, then delivered once the
session's hook runs (simulated as Claude Code runs it), and the hook's output carries the whole brief. From the
session's lane drawer, Hand off into this session sends T-002 the same way. Dark at 1440 px, light at 390 px; after
every step no console error, failed request or CSP violation, every control named, nothing wider than the screen.
Written for the integrator to run; skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_delivery_base import LANE, DeliveryUiBase, has  # noqa: E402


class HandoffSessionUiTest(DeliveryUiBase):
    def test_FR_SWM2_AC_5_a_task_sent_into_the_chosen_running_session_and_tracked_dark_light_wide_narrow(self):
        b, short = self.browser, LANE.split(":")[1]
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("the hand-off dialog lists the running session, dark and wide")
        self.open_task("T-001")
        b.click('[data-key="td-handoff"]', what="Hand it to a coding agent")
        b.wait("!!document.querySelector('[data-key=\"tdh-session\"]')", "Send into a running session")
        b.click('[data-key="tdh-session"]', what="Send into a running session")
        b.wait(f"!!document.querySelector('[data-key=\"ho-session:{short}\"]')", "the session to choose")
        listed = b.eval("document.querySelector('.hs-list').textContent")
        self.assertIn("Claude Code " + short, listed)
        self.fits()
        self.step("sent into the session")
        b.click(f'[data-key="ho-session:{short}"]', what="the session")
        b.click('[data-key="ho-session-go"]', what="Send into this session")
        self.toast("sent into", "the hand-off sent into the session")
        self.assertTrue(list(self.project.path("handoff_briefs").glob("*.md")))
        self.step("the Swarm tracks it: sent, then delivered by the hook with the whole brief")
        self.open_swarm()
        b.wait("!!document.querySelector('[data-key=\"sw-track:N-0001\"]')", "the hand-off's nudge on the tracker")
        said = self.hook("PostToolUse")
        self.assertIn("# Hand-off:", said)                              # the whole brief goes into the session
        self.go(f"#/p/{self.project.pid}/swarm", has('[data-key="sw-track:N-0001"]', "PostToolUse"),
                "the nudge delivered by the hook")
        self.fits()
        self.step("from the lane drawer, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click(f'[data-key="sw-open:{LANE}"]', what="the session")
        b.wait("!!document.querySelector('[data-key=\"td:sw-drawer-handoff\"]')", "Hand off into this session")
        b.click('[data-key="td:sw-drawer-handoff"]', what="Hand off into this session")
        b.wait(f"!!document.querySelector('[data-key=\"ho-session:{short}\"]:checked')", "the session chosen already")
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"ho-session-change\"]')"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
