"""FR-SWV1-AC-8 in a real browser: Agent activity leads with every agent across projects. The list shows each lane
grouped by project with its state and cost ('not measured', never $0), the filters (project, tool, band, state
chips, window) narrow it and are kept in the address, a row opens that project's swarm on the lane, and the reach
grid stays below. Dark at 1440 px, light at 390 px; no console error, failed request or CSP violation; nothing wider
than the screen. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, SwarmViewUi  # noqa: E402


class SwarmAcrossUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_8_every_agent_across_projects_filtered_with_its_cost_and_a_row_to_its_swarm(self):
        b, pid = self.browser, self.project.pid
        self.wide_dark()
        self.step("every agent across projects")
        self.go("#/agents", "!!document.querySelector('.sw-across .sw-xrow')", "the list")
        said = self.text(".sw-across")
        self.assertIn("Tool loans", said)
        self.assertIn("not measured", said)
        self.assertNotIn("$0.00 measured, 0 not", said)
        self.assertTrue(self.there(".sw-matrix"), "the reach grid stays")
        self.fits()
        self.step("a state chip filters and is kept in the address")
        b.click('[data-key="sw-x-state:active"]', what="active")
        b.wait("location.hash.includes('state=active')"
               " && (document.querySelector('[data-key=\"sw-x-state:active\"]') || {}).getAttribute?.('aria-pressed') === 'true'",
               "the filter in the address")
        self.assertEqual(self.pressed("sw-x-state:active"), "true")
        self.step("a row opens the project's swarm on the lane")
        b.click(f'[data-key="sw-x:{pid}:{LANE}"] a', what="the lane")
        b.wait("!!document.querySelector('#td-drawer .sw-drawer')", "the lane's drawer on its swarm")
        b.click('[data-key="td:close"]', what="Close")
        self.step("the deep link, light and narrow")
        self.narrow_light()
        self.go("#/agents?tool=claude-code", "!!document.querySelector('.sw-across .sw-xrow')", "filtered by tool")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"sw-x-tool\"]').value"), "claude-code")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
