"""FR-SWV1-AC-5 in a real browser: Needs you with a checkbox per item, Select all and the batch bar (Snooze N for a
day, signed); Quiet this kind… keeps a rule for this project, said plainly, and the item moves under 'Quieted by your
rules' with Undo; the agent's lane stays. Dark at 1440 px, light at 390 px; no console error, failed request or CSP
violation; every control named. Run by the integrator (needs Chrome)."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_ui import LANE, SwarmViewUi  # noqa: E402


class SwarmAttentionUiTest(SwarmViewUi):
    def test_FR_SWV1_AC_5_select_snooze_quiet_a_kind_undo_and_the_lane_stays(self):
        b, pid = self.browser, self.project.pid
        self.nudged(minutes_ago=30)
        self.wide_dark()
        self.step("Needs you with its batch bar")
        self.go(f"#/p/{pid}/swarm", "!!document.querySelector('[data-key=\"sw-select-all\"]')", "Needs you")
        self.assertTrue(b.eval("document.querySelector('[data-key=\"sw-batch-snooze\"]').disabled"))
        b.click('[data-key="sw-select-all"]', what="Select all")
        self.assertFalse(b.eval("document.querySelector('[data-key=\"sw-batch-snooze\"]').disabled"))
        self.fits()
        self.step("Quiet this kind… for this project")
        b.click('[data-key="sw-quiet-kind:0"]', what="Quiet this kind")
        b.wait(self.says("#modal", "on this project only"), "the rule form")
        b.click('[data-key="sw-rule-save"]', what="Keep this rule")
        self.toast("quieted on this project only", "the rule kept")
        b.wait(self.says(".sw-quieted", "Quieted by your rules"), "quieted")
        self.assertTrue(self.there(f'.tl-track[data-row="{LANE}"]'), "the lane stays")
        rules = json.loads(self.project.path("swarm_attention.json").read_text(encoding="utf-8"))["rules"]
        self.assertEqual(rules[0]["scope"], "project")
        self.step("Undo takes the rule away")
        b.eval("document.querySelector('.sw-quieted').open = true")
        b.click('[data-key="sw-quiet-undo:0"]', what="Undo")
        self.toast("removed", "the rule removed")
        self.step("light and narrow")
        self.narrow_light()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
