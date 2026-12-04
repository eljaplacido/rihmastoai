"""FR-HOF1-AC-5 in a real browser (headless Chrome over the DevTools protocol): a hand-off's tracker where it is.

Task T-002 is handed to Claude Code (copied). Its panel shows Handed to coding agents with the same steps the Board
shows; the hand-off's message in the Agent channel shows them too. The agent answers in the channel: the steps say
answered, with Link this reply where the Board offers it. Dark at 1440 px, light at 390 px; after every step no
console error, failed request or CSP violation, every control named, nothing wider than the screen. Written for the
integrator to run; skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_delivery_base import DeliveryUiBase, has  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import handoff_state, task_detail  # noqa: E402


class HandoffTrackerUiTest(DeliveryUiBase):
    def test_FR_HOF1_AC_5_the_task_panel_and_the_channel_message_show_the_boards_steps_dark_light_wide_narrow(self):
        b, p = self.browser, self.project
        got = task_detail.handoff(p, "T-002", to="claude-code", person="Dana Example", persona="developer")
        mid = got["message"]["id"]
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("the task's panel, dark and wide")
        self.open_task("T-002")
        b.wait("!!document.querySelector('.ho-here:not([hidden]) .ho-list')", "the hand-off's steps on the panel")
        board = next(s for s in handoff_state.states(p) if s["handoff"] == mid)
        panel = b.eval("document.querySelector('.ho-here').textContent")
        for s in board["steps"][:2]:
            self.assertIn(s.get("word") or s["id"], panel)                   # the Board's own words
        self.open_task("T-001")
        self.assertTrue(b.eval("!document.querySelector('.ho-here') || document.querySelector('.ho-here').hidden"))
        self.fits()
        self.step("the hand-off's message in the channel")
        self.go(f"#/p/{p.pid}/agents", f"!!document.querySelector('[data-id=\"{mid}\"] .ho-in-channel:not([hidden])')",
                "the steps under the hand-off message")
        self.step("the agent answers: answered, Link this reply where offered")
        ch.post(p, author=ch.agent("claude-code", "Dana Example", "developer"), kind="answer",
                text="T-002 done: the tax shows.", refs={"tasks": ["T-002"]})
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_task("T-002")
        b.wait(has(".ho-here", "nswer"), "the answer on the panel's steps")
        # returning to the channel refreshes the hand-off tracker without stale cache
        self.go(f"#/p/{p.pid}/agents", has(f'[data-id="{mid}"] .ho-in-channel', "nswer"),
                "the channel tracker updated to answered")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
