"""FR-SWV1-AC-1 in a real browser: the swarm's strip filters the agents. A tile is a toggle (aria-pressed), the lanes
and Needs you show only its agents with "Showing: ... · Show all", Show all restores them, and the ?filter=failed
deep link opens the swarm filtered. Dark at 1440 px, light at 390 px; no console error, failed request or CSP
violation; every control named; nothing wider than the screen. Run by the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, SwarmViewUi  # noqa: E402


class SwarmStripUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_1_a_tile_filters_the_agents_show_all_restores_and_the_deep_link_opens_filtered(self):
        b, pid = self.browser, self.project.pid
        self.failed_today()
        self.wide_dark()
        self.step("the strip's tiles")
        self.go(f"#/p/{pid}/swarm", "!!document.querySelector('[data-key=\"sw-kpi:offline\"]')", "the strip")
        for key in ("active", "waiting", "stuck", "offline", "failed", "open", "cost", "usage"):
            self.assertTrue(self.there(f'[data-key="sw-kpi:{key}"]'), key)
        self.assertEqual(self.pressed("sw-kpi:active"), "false")
        self.fits()
        self.step("active now filters the lanes")
        b.click('[data-key="sw-kpi:active"]', what="active now")
        b.wait("(document.querySelector('.sw-showing') || {}).textContent?.includes('Showing: active now')", "Showing")
        self.assertEqual(self.pressed("sw-kpi:active"), "true")
        self.assertIn("filter=active", b.eval("location.hash"))
        self.assertTrue(self.there(f'.tl-track[data-row="{LANE}"]'))
        self.fits()
        self.step("Show all restores every lane")
        b.click('[data-key="sw-show-all"]', what="Show all")
        b.wait("!document.querySelector('.sw-showing')", "the filter cleared")
        self.assertNotIn("filter=", b.eval("location.hash"))
        self.step("the deep link ?filter=failed, light and narrow")
        self.narrow_light()
        self.go(f"#/p/{pid}/swarm?filter=failed", self.says(".sw-showing", "failures today"),
                "the swarm filtered by failures today")
        self.assertEqual(self.pressed("sw-kpi:failed"), "true")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
