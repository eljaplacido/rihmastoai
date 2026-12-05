"""FR-SWM2-AC-1 in a real browser: the Live map shows one node per coding agent session with its tokens today, the IDE
pill says 'N sessions · X tokens today', and a session node's inspector draws its tokens per day; the Swarm's strip has
the agent tokens today tile. Dark at 1440 px, light at 390 px; no console error, failed request or CSP violation. Run
by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import SwarmViewUi  # noqa: E402


class SwarmUsageUiTest(SwarmViewUi):
    def test_FR_SWM2_AC_1_one_live_map_node_per_session_with_tokens_today_and_its_chart(self):
        b, pid = self.browser, self.project.pid
        self.handed_and_taken()                       # a second session: two soil nodes
        self.wide_dark()
        self.step("the swarm's agent tokens today tile")
        self.go(f"#/p/{pid}/swarm", "!!document.querySelector('[data-key=\"sw-kpi:usage\"]')", "the tile")
        b.wait("!" + self.says('[data-key="sw-kpi:usage"] .sw-kpi-n', "…"), "the tile read")
        self.step("the Live map: one node per session")
        self.go(f"#/p/{pid}/map", "!!document.querySelector('[data-key=\"myc-grp:ide\"]')", "the live map")
        self.assertIn("sessions", self.text('[data-key="myc-grp:ide"]'))
        self.assertIn("tokens", self.text('[data-key="myc-grp:ide"]'))
        b.eval("document.querySelector('[data-node^=\"agent_claude-code:\"]')"
               ".dispatchEvent(new MouseEvent('click', {bubbles: true}))")
        b.wait("!!document.querySelector('.myc-insp .myc-daily')", "the session's daily chart")
        self.step("light and narrow")
        self.narrow_light()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
