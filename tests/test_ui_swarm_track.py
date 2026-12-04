"""FR-SWM2-AC-6 in a real browser (headless Chrome over the DevTools protocol): the nudge tracker past delivered.

A nudge to the running Claude Code session (a fixture agent home) is delivered by its hook and then Seen once the
session's hook runs again (simulated as Claude Code runs it); a withdrawn nudge offers Send again, which makes a new
nudge repeating it; an answered nudge offers Read the answer (the agent's answer in the channel) and Reply, threaded
under the answer. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Written for the integrator to run; skipped when
Chrome is not installed.
"""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_delivery_base import SID, DeliveryUiBase, has  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import nudge  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


def item(nid: str, words: str) -> str:
    return has(f'[data-key="sw-track:{nid}"]', words)


class SwarmTrackUiTest(DeliveryUiBase):
    def test_FR_SWM2_AC_6_seen_send_again_read_the_answer_and_reply_dark_light_wide_narrow(self):
        b, p = self.browser, self.project
        gone = nudge.create(p, to="claude-code", session=SID[:8], text="Where does T-001 stand?", **DANA)
        nudge.withdraw(p, gone["id"], **DANA)
        asked = nudge.create(p, to="claude-code", session=SID[:8], text="Is the cart test green?", **DANA)
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("delivered, then seen")
        self.hook("PostToolUse")
        time.sleep(1.2)
        self.hook("Stop")                                               # the session acted after the delivery
        self.open_swarm()
        b.wait(item(asked["id"], "Seen"), "the Seen step")
        self.fits()
        self.step("Send again on the withdrawn nudge")
        b.click(f'[data-key="sw-resend:{gone["id"]}"]', what="Send again")
        self.toast("again", "sent again")
        rows = json.loads(p.path("agent_mailbox.json").read_text(encoding="utf-8"))["nudges"]
        self.assertEqual(rows[-1]["refs"]["resend_of"], gone["id"])
        self.step("the agent answers: Read the answer and Reply")
        answer = ch.post(p, author=ch.agent("claude-code", "Dana Example", "developer"), kind="answer",
                         text="Green: 12 passed.", refs={"message": asked["message"]})
        self.open_swarm()
        b.wait(f"!!document.querySelector('[data-key=\"sw-answer:{asked['id']}\"]')", "Read the answer")
        self.assertIn(answer["id"], b.eval(f"document.querySelector('[data-key=\"sw-answer:{asked['id']}\"]').href"))
        b.click(f'[data-key="sw-reply:{asked["id"]}"]', what="Reply")
        b.type("#sw-reply-text", "Thanks: now the tax test.")
        b.click('[data-key="sw-reply-go"]', what="Send the reply")
        self.toast("replies to " + answer["id"], "the reply threaded under the answer")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm()
        b.wait(item(asked["id"], "Seen"), "the tracker, narrow")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
