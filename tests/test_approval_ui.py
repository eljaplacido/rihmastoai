"""FR-APL1 in a real browser (headless Chrome over the DevTools protocol): approval fatigue in People in the loop.

Three agent actions wait (low, low, critical). A person ticks all three and approves them together: the two low ones
are approved in their name, the critical one is held and said; then they set a balanced standing rule, and a new
low-risk ask is approved at once while the view says by which rule. Dark at 1440 px, light at 390 px; after every
step no console error, failed request or CSP violation, every control named, nothing wider than the screen.
Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON  # noqa: E402

from kernel import action_gate, approval_rules  # noqa: E402


class ApprovalUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for i, risk in enumerate(("low", "low", "critical")):
            action_gate.request_approval(cls.project, agent="claude-code", action=f"step {i}: npm run build",
                                         risk=risk, target="src/app.py", operator="Elja")

    def test_FR_APL1_AC_8_decide_together_and_a_standing_rule_in_chrome_dark_light_wide_narrow(self):
        b, p = self.browser, self.project
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("three agent actions wait, dark and wide")
        self.open_loop()
        b.wait("!!document.querySelector('[data-control=\"actions_batch_decide\"]')", "the agent actions")
        self.assertIn("Pending agent actions (3)", b.eval("document.querySelector('.actq-holder').textContent"))
        self.fits()
        self.step("approve all three together: the critical one is held")
        for rid in ("ACT-0001", "ACT-0002", "ACT-0003"):
            b.click(f'[data-key="act-pick:{rid}"]', what=f"Select {rid}")
        b.click('[data-control="actions_batch_decide"]', text="Approve selected", what="Approve selected")
        self.toast("2 marked approve", "the batch said, with what it held")
        self.assertEqual([action_gate.get(p, r)["state"] for r in ("ACT-0001", "ACT-0002", "ACT-0003")],
                         ["approved", "approved", "pending"])
        self.assertEqual(action_gate.get(p, "ACT-0001")["decision"]["person"], PERSON)
        b.wait("document.querySelector('.actq-holder').textContent.includes('Pending agent actions (1)')",
               "only the critical one left")
        self.step("a balanced standing rule, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.choose('[data-control="approval_rules"]', "balanced")
        b.click(f'[data-key="apl-set:{p.pid}"]', what="Set")
        self.toast("Standing rule set", "the rule said")
        self.assertEqual(approval_rules.rules(p)["preset"], "balanced")
        self.assertEqual(approval_rules.rules(p)["rule"]["by"], PERSON)
        self.fits()
        self.step("a new routine ask is approved at once by the rule")
        made = action_gate.request_approval(p, agent="claude-code", action="npm test", risk="low", operator="Elja")
        self.assertEqual((made["state"], made["decision"]["rule"]), ("approved", "AR-1"))
        self.open_loop()
        b.wait("document.querySelector('[data-key=\"approval-rules:" + p.pid + "\"]').textContent.includes('AR-1 by')",
               "the rule, its author and today's count")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
