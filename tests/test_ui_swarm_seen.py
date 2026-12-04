"""FR-SWV1-AC-7 in a real browser: an agent that cannot be heard is never hidden. On the project whose folder is not on
this computer its lane is hatched and says so; on the adopted project, after Connect it with no hook heard, the lane
waits for its first heartbeat and then says heard; the nudge composer says what a nudge does now (queued, or can't
deliver until connected). Dark at 1440 px, light at 390 px; no console error, failed request or CSP violation. Run by
the integrator (needs Chrome)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, SwarmViewUi  # noqa: E402


class SwarmSeenUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_7_last_seen_waiting_for_the_first_heartbeat_and_the_delivery_words(self):
        b, pid = self.browser, self.project.pid
        self.wide_dark()
        self.step("the composer says what a nudge does now")
        self.go(f"#/p/{pid}/swarm", f"!!document.querySelector('[data-key=\"sw-nudge:{LANE}\"]')", "the swarm")
        b.click(f'[data-key="sw-nudge:{LANE}"]', what="Nudge")
        b.wait(self.says("#modal .sw-delivery", "Delivery:"), "the delivery words")
        self.assertRegex(self.text("#modal .sw-delivery"), "queued|can't deliver|delivers at its next")
        b.eval("document.querySelector('#modal .sw-compose .btns .btn.small').click()")   # Cancel: nothing sent
        self.step("the heartbeat flips to heard once the hook runs")
        self.heard()
        b.click('[data-key="sw-window:7d"]', what="7 days")
        b.wait(self.says(f'[data-key="sw-lead:{LANE}"]', "heard "), "heard")
        self.step("a folder on another computer keeps its hatched lane, light and narrow")
        self.narrow_light()
        self.go(f"#/p/{self.other.pid}/swarm",
                f"location.hash.includes({self.other.pid!r}) && !!document.querySelector('.tl-track.off')"
                " && (document.querySelector('.sw-agents') || {}).textContent?.includes('not on this computer')",
                "the hatched lane")
        self.assertIn("not on this computer", self.text(".sw-agents"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
