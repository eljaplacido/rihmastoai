"""FR-SWV1-AC-3 and AC-4 in a real browser: Lanes | Hand-off graph draws the graph with the knowledge graph's kit
(one tab stop, the arrow keys move between nodes, a session node opens its drawer) and the table of every edge beside
it, a record opening the tracker item; By goal groups the lanes under their goal with 'No goal said' for the rest;
both are kept in the address (?view=graph, ?group=goal). Dark at 1440 px, light at 390 px; no console error, failed
request or CSP violation; nothing wider than the screen. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import SwarmViewUi  # noqa: E402


class SwarmGraphUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_3_AC_4_the_hand_off_graph_with_its_table_keyboard_and_drawer_and_lanes_by_goal(self):
        b, pid = self.browser, self.project.pid
        self.handed_and_taken("T-012")
        self.nudged()
        self.wide_dark()
        self.step("the hand-off graph")
        self.go(f"#/p/{pid}/swarm", "!!document.querySelector('[data-key=\"sw-view:graph\"]')", "the view switch")
        b.click('[data-key="sw-view:graph"]', what="Hand-off graph")
        b.wait("!!document.querySelector('.sw-graph .gv-svg .gv-n')", "the graph drawn")
        self.assertIn("view=graph", b.eval("location.hash"))
        self.assertIn("Hand-off graph", b.eval("document.querySelector('.sw-graph .gv-svg').ariaLabel"))
        self.assertGreaterEqual(b.eval("document.querySelectorAll('.sw-graph table tbody tr').length"), 2)
        self.fits()
        self.step("the keyboard moves between nodes; a session node opens its drawer")
        b.eval("document.querySelector('.sw-graph .gv-n[tabindex=\"0\"]').focus()")
        b.key("ArrowRight", 39)
        b.eval("document.querySelector('.sw-graph .gv-n[data-kind=\"session\"]').focus()")
        b.key("Enter", 13)
        b.wait("!!document.querySelector('#td-drawer .sw-drawer')", "the session's drawer from its node")
        b.click('[data-key="td:close"]', what="Close")
        self.step("a record in the table opens the tracker item")
        b.eval("document.querySelector('.sw-graph table [data-key^=\"sw-edge:\"]').click()")
        b.wait("!!document.querySelector('#td-drawer [data-key=\"td:sw-item-channel\"]')", "the tracker item's drawer")
        b.click('[data-key="td:close"]', what="Close")
        self.step("clicking By goal while in graph view leaves graph view")
        b.click('[data-key="sw-group:goal"]', what="By goal")
        b.wait("!!document.querySelector('.sw-goals .sw-goal')", "goals after leaving graph")
        self.assertNotIn("view=graph", b.eval("location.hash"))
        self.assertEqual(b.eval("document.querySelector('[data-key=\"sw-view:lanes\"]').getAttribute('aria-checked')"),
                         "true")
        b.click('[data-key="sw-view:graph"]', what="back to Hand-off graph")
        b.wait("!!document.querySelector('.sw-graph .gv-svg .gv-n')", "graph again")
        self.step("lanes grouped by goal via direct link, light and narrow")
        self.narrow_light()
        self.go(f"#/p/{pid}/swarm?group=goal", "!!document.querySelector('.sw-goals .sw-goal')", "the goals")
        said = self.text(".sw-goals")
        self.assertIn("T-012", said)
        self.assertIn("No goal said", said)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
