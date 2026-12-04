"""FR-LMP1-AC-3 in a real browser (headless Chrome over the DevTools protocol): the Live map's "things need you".

A project with an open decision (People in the loop needs attention) and blind spots not connected yet. On its Live
map, the list says "N things need you" for exactly the nodes the map draws as needing attention or not connected; Show
on map selects that node in the inspector; the Needs attention group leaves every other node dimmed; Open goes to the
node's own place. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
Written for the integrator; never run by the building wave.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)

from kernel import map_attention  # noqa: E402

NEEDS = "[...document.querySelectorAll('.myc-svg .myc-node')].filter((g) => /myc-st-(attention|missing)/.test(g.className.baseVal)).map((g) => g.dataset.node).sort()"
LISTED = "[...document.querySelectorAll('.myc-attn-item')].map((li) => li.dataset.key.split(':')[1]).sort()"
LIT = "[...document.querySelectorAll('.myc-svg .myc-node:not(.is-dim)')].map((g) => g.dataset.node).sort()"


class LiveMapAttentionUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    def open_map(self, pid: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/map"})
        b.wait("!!document.querySelector('[data-control=\"map_attention\"]') && "
               "!!document.querySelector('.myc-svg .myc-node')", "the Live map and its list")

    def the_list_is_the_maps(self, pid: str) -> list:
        b = self.browser
        listed, drawn = b.eval(LISTED), b.eval(NEEDS)
        self.assertEqual(listed, drawn, "the list holds exactly the nodes drawn as needing you")
        n = len(listed)
        self.assertEqual(b.eval("document.querySelector('.myc-attn h3').textContent"),
                         "1 thing needs you" if n == 1 else f"{n} things need you")
        kernel = sorted(i["id"] for i in map_attention.needs_you(self.factory.project(pid)))
        self.assertEqual(listed, kernel, "the view and the kernel (Ask Rihma's list) say the same")
        return listed

    def test_FR_LMP1_AC_3_things_need_you_list_show_on_map_group_and_open_dark_light_wide_narrow(self):
        b, other = self.browser, self.other              # Room bookings: an open question waits on people
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the Live map's list, dark and wide")
        self.open_map(other.pid)
        listed = self.the_list_is_the_maps(other.pid)
        self.assertIn("hitl", listed)
        self.fits()
        self.step("Show on map selects the node")
        b.click('[data-key="myc-attn-show:hitl"]', what="Show on map for People in the loop")
        b.wait("!!document.querySelector('[data-node-detail=\"hitl\"]')", "the inspector on People in the loop")
        self.assertTrue(b.eval("document.querySelector('.myc-node[data-node=\"hitl\"]').classList.contains('is-sel')"))
        self.step("the Needs attention group lights only what needs you")
        b.click('[data-key="myc-grp:attention"]', what="the Needs attention group")
        b.wait("document.querySelector('[data-key=\"myc-grp:attention\"]').getAttribute('aria-checked') === 'true'",
               "the group chosen")
        self.assertEqual(b.eval(LIT), listed)
        self.step("Open goes to the node's place")
        route = b.eval("document.querySelector('[data-key=\"myc-attn-open:hitl\"]').getAttribute('href')")
        self.assertEqual(route, f"#/p/{other.pid}/loop")
        b.click('[data-key="myc-attn-open:hitl"]', what="Open for People in the loop")
        b.wait(f"location.hash === {json.dumps(route)}", "People in the loop opened")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_map(other.pid)
        self.the_list_is_the_maps(other.pid)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
