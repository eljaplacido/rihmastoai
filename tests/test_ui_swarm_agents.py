"""FR-SWV1-AC-2 in a real browser: the roster and the lanes are one card (sw-agents). Each coding session's row leads
with its state, its heartbeat ("no hook heard" until the hook runs, then "heard ..."), its reach and Nudge; a hand-off
taken by a session is an SVG arrow on the lanes and the line under the chart counts it; the row's buttons are reached
by the keyboard; dark wide and light narrow (the lead stacks), with no console error or CSP violation. Run by the
integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, LANE2, SwarmViewUi  # noqa: E402


class SwarmAgentsUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_2_one_card_row_leads_with_state_heartbeat_and_nudge_and_a_hand_off_arrow(self):
        b, pid = self.browser, self.project.pid
        self.handed_and_taken()
        self.wide_dark()
        self.step("one card, one row per agent")
        self.go(f"#/p/{pid}/swarm", f"!!document.querySelector('[data-key=\"sw-lead:{LANE}\"]')", "the agents card")
        self.assertEqual(b.eval("document.querySelectorAll('[data-id=\"sw-agents\"]').length"), 1)
        self.assertFalse(self.there('[data-id="sw-roster"]'))
        lead = self.text(f'[data-key="sw-lead:{LANE}"]')
        self.assertIn("no hook heard", lead)
        self.assertTrue(self.there(f'[data-key="sw-lead:{LANE}"] [data-key="sw-nudge:{LANE}"]'))
        self.step("the hand-off taken by the second session is an arrow")
        self.assertTrue(self.there(f'[data-key="sw-lead:{LANE2}"]'))
        self.assertGreaterEqual(b.eval("document.querySelectorAll('.sw-agents .tl-link').length"), 1)
        self.assertIn("1 hand-off", self.text(".sw-arrows"))
        self.fits()
        self.step("the hook is heard: the heartbeat says so")
        self.heard()
        b.click('[data-key="sw-window:7d"]', what="7 days")
        b.wait(self.says(f'[data-key="sw-lead:{LANE}"]', "heard "), "heard")
        self.step("the row's Open is reached by the keyboard and opens the drawer")
        b.eval(f"document.querySelector('[data-key=\"sw-open:{LANE}\"]').focus()")
        b.key("Enter", 13)
        b.wait("!!document.querySelector('#td-drawer .sw-todos')", "the session's drawer")
        b.click('[data-key="td:close"]', what="Close")
        self.step("light and narrow: the lead stacks")
        self.narrow_light()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
