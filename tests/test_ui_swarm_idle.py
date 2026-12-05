"""FR-SWV1-AC-9 in a real browser: an idle session with open to-dos has its line above the lanes saying how to wake
it, and its Nudge opens the composer prefilled 'Carry on with <first open to-do>, or say in the agent channel what
blocks you.'; nothing is sent until Send. Dark at 1440 px, light at 390 px; no console error, failed request or CSP
violation. Run by the integrator (needs Chrome)."""

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_fixture import claude_session, now_utc  # noqa: E402
from swarm_view_ui import SwarmViewUi  # noqa: E402

SID3 = "9a8b7c6d-3333-4444-8555-666677778888"


class SwarmIdleUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_9_the_idle_line_and_its_prefilled_nudge(self):
        b, pid = self.browser, self.project.pid
        now = now_utc()
        claude_session(self.agent_home, self.folder, SID3, started=now - dt.timedelta(hours=5),
                       last=now - dt.timedelta(hours=2),
                       todos=[("Fix the return form", "in_progress"), ("Test the return form", "pending")],
                       title="Fix the return form")
        lane = "claude-code:9a8b7c6d"
        self.wide_dark()
        self.step("the idle line")
        self.go(f"#/p/{pid}/swarm", f"!!document.querySelector('[data-key=\"sw-idle:{lane}\"]')", "the idle line")
        self.assertIn("is idle with 2 to-do(s) open", self.text(f'[data-key="sw-idle:{lane}"]'))
        self.step("its Nudge is prefilled and nothing is sent")
        b.click(f'[data-key="sw-idle-nudge:{lane}"]', what="Nudge on the idle line")
        b.wait(self.says('[data-key="sw-text"]', "Carry on with Fix the return form", "value"), "prefilled")
        self.assertFalse(self.project.path("agent_mailbox.json").exists())
        b.eval("document.querySelector('#modal .sw-compose .btns .btn.small').click()")
        self.step("light and narrow")
        self.narrow_light()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
