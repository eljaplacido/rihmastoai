"""FR-SWM2-AC-7 in a real browser: a session's drawer leads with 'Why it is flagged' (a nudge it cannot hear, with its
fix), draws its tokens per day, and says 'Cost not measured' with why and Price a model while its model has no price;
the drawer's chip takes the worst flag's tone. Dark at 1440 px, light at 390 px; no console error, failed request or
CSP violation. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, SwarmViewUi  # noqa: E402


class SwarmDrawerUsageUiTest(SwarmViewUi):
    def test_FR_SWM2_AC_7_the_drawer_says_why_it_is_flagged_its_tokens_per_day_and_cost_not_measured(self):
        b, pid = self.browser, self.project.pid
        self.nudged(minutes_ago=30)
        self.wide_dark()
        self.step("the drawer")
        self.go(f"#/p/{pid}/swarm/{LANE}", "!!document.querySelector('#td-drawer .sw-usage')", "the drawer's usage")
        self.assertTrue(self.there("#td-drawer .sw-usage .viz.columns"), "tokens per day drawn")
        self.assertIn("Cost not measured", self.text("#td-drawer .sw-usage"))
        self.assertTrue(self.there('#td-drawer [data-key="sw-price-model"]'))
        first = b.eval("document.querySelector('#td-drawer .sw-drawer').firstElementChild.className")
        self.assertIn("sw-flags", first)
        self.assertIn("Why it is flagged", self.text("#td-drawer .sw-flags"))
        self.assertTrue(self.there('#td-drawer .sw-flag[data-key="sw-flag:not_hearing"]'), "a real flag rendered")
        self.assertIn("Evidence:", self.text('#td-drawer .sw-flag[data-key="sw-flag:not_hearing"]'))
        self.assertTrue(self.there('#td-drawer .sw-flag .btns button'), "the flag's fix button")
        self.step("light and narrow")
        b.click('[data-key="td:close"]', what="Close")
        self.narrow_light()
        b.click(f'[data-key="sw-open:{LANE}"]', what="Open")
        b.wait("!!document.querySelector('#td-drawer .sw-usage')", "the drawer's usage, narrow")
        self.fits()
        b.click('[data-key="td:close"]', what="Close")
        self.check()


if __name__ == "__main__":
    unittest.main()
