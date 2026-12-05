"""FB-0003, FR-LMP1-AC-5 in a real browser (headless Chrome over the DevTools protocol): no lens hides what needs you.

On a project with an open decision (People in the loop needs attention, its lenses business, concept and compliance),
the Operations lens dims People in the loop on the map, yet the "things need you" list still shows it with Open, Open
goes to its place, and Take me there from Ask Rihma's answer lights the list (control map_attention). Dark at 1440 px,
light at 390 px; after every step no console error, failed request or CSP violation, every control named, nothing
wider than the screen. Skipped when Chrome is not installed. Written for the integrator; never run by the building
wave.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)


class MapAttentionLensUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    def open_map(self, pid: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/map"})
        b.wait("!!document.querySelector('[data-key=\"myc-attn:hitl\"]') && "
               "!!document.querySelector('.myc-node[data-node=\"hitl\"]')", "the Live map and its list")

    def lens_hides_the_node_not_the_list(self, pid: str) -> None:
        b = self.browser
        b.click('[data-key="myc-lens:operations"]', what="the Operations lens on the map")
        b.wait("document.querySelector('[data-key=\"myc-lens:operations\"]').getAttribute('aria-checked') === 'true'",
               "the Operations lens chosen")
        self.assertTrue(b.eval("document.querySelector('.myc-node[data-node=\"hitl\"]').classList.contains('is-dim')"),
                        "the lens dims People in the loop on the map")
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"myc-attn:hitl\"]')"),
                        "the list still shows it: a lens never hides what needs you")
        route = b.eval("document.querySelector('[data-key=\"myc-attn-open:hitl\"]').getAttribute('href')")
        self.assertEqual(route, f"#/p/{pid}/loop")
        b.click('[data-key="myc-attn-open:hitl"]', what="Open for People in the loop")
        b.wait(f"location.hash === {json.dumps(route)}", "People in the loop opened")

    def test_FR_LMP1_AC_5_a_lens_that_hides_a_node_keeps_it_in_the_list_and_open_goes_there_dark_light(self):
        b, other = self.browser, self.other
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("a lens that dims the node, dark and wide")
        self.open_map(other.pid)
        self.lens_hides_the_node_not_the_list(other.pid)
        self.fits()
        self.step("Take me there from Ask Rihma lights the list")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{other.pid}/overview"})
        b.click("#assistant-fab", what="Ask Rihma")
        b.type("#as-q", "what needs attention on the map?")
        b.click("#as-send", what="Send")
        b.wait("[...document.querySelectorAll('#as-log .msg.bot')].some((x) => x.textContent.includes("
               "'People in the loop'))", "Ask Rihma's answer naming People in the loop")
        b.click("#as-log .msg.bot button", text="Take me there", what="Take me there")
        b.wait(f"location.hash === {json.dumps('#/p/' + other.pid + '/map')} && "
               "!!document.querySelector('[data-control=\"map_attention\"].flash')", "the map's list highlighted")
        if b.eval("!document.querySelector('#assistant').hidden"):
            b.click("#as-close", what="Close Ask Rihma")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_map(other.pid)
        self.lens_hides_the_node_not_the_list(other.pid)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
