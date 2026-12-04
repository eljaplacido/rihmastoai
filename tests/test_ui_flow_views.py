"""FR-VIZ1-AC-3 in a real browser: the Swarm's 'Who hands off to whom' and Automations' 'What feeds what' are drawn
with the kit's layered flow (dag.js): a table twin, one tab stop with the arrow keys, Enter on a node opens its
drawer. Both at 1440 px dark and 390 px light; no console error, failed request or CSP violation; nothing wider than
the screen. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import SwarmViewUi  # noqa: E402


class FlowViewsUiTest(SwarmViewUi):
    def flow(self, card: str) -> None:
        b = self.browser
        self.assertTrue(self.there(f"{card} .viz.dag .dag-svg"), card)
        self.assertTrue(self.there(f"{card} details.viz-twin table"), "the table twin")
        stops = b.eval(f"document.querySelectorAll('{card} .dag-svg [tabindex=\"0\"]').length")
        self.assertEqual(stops, 1, "one tab stop")
        b.eval(f"document.querySelector('{card} .dag-svg [tabindex=\"0\"]').focus()")
        b.key("ArrowRight", 39)
        b.key("Enter", 13)
        b.wait("!!document.querySelector('#td-drawer[open]')", "a node's drawer")
        b.click('[data-key="td:close"]', what="Close")

    def test_FR_VIZ1_AC_3_both_flows_with_their_table_keyboard_and_drawer_dark_light_wide_narrow(self):
        pid = self.project.pid
        self.handed_and_taken()
        self.nudged()
        self.wide_dark()
        self.step("who hands off to whom")
        self.go(f"#/p/{pid}/swarm", "!!document.querySelector('.sw-flow .dag-svg')", "the swarm's flow")
        self.flow(".sw-flow")
        self.fits()
        self.step("what feeds what, light and narrow")
        self.narrow_light()
        self.go(f"#/p/{pid}/automations", "!!document.querySelector('[data-id=\"amp-flow\"]')", "the automations' flow")
        if self.there('[data-id="amp-flow"] .dag-svg'):
            self.flow('[data-id="amp-flow"]')
        else:
            self.assertIn("Nothing runs by itself here yet", self.text('[data-id="amp-flow"]'))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
