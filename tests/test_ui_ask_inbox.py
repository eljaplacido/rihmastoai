"""FR-XAG2-AC-9 in a real browser (headless Chrome over the DevTools protocol): asks delivered automatically.

An ask to claude-code on gpu-box waits in the project's Asks to agents and says nothing delivers it automatically.
Deliver asks automatically: a developer gives claude-code on gpu-box an inbox, shown once with the poller's command
to copy; the token list says platform-wide, scoped to this project, never fetched. The agent's poller fetches (the
cockpit's intake door, called as the poller calls it): the ask row says fetched by its inbox, the token row says when;
the agent's answer comes back into the ask. Revoke ends the token. Settings > Machines shows the inbox block for
every project. Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. Written for the integrator to run; skipped when Chrome is not
installed.
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_delivery_base import MACHINE, DeliveryUiBase, has  # noqa: E402

from kernel import ask_inbox, asks  # noqa: E402


class AskInboxUiTest(DeliveryUiBase):
    def channel(self, ready: str, what: str) -> None:
        self.go(f"#/p/{self.project.pid}/agents", ready, what)

    def test_FR_XAG2_AC_9_an_inbox_shown_once_fetched_answered_and_revoked_dark_light_wide_narrow(self):
        b, p = self.browser, self.project
        aid = asks.create(p, to="claude-code", machine=MACHINE, text="Run the GPU suite and say what fails.",
                          person="Dana Example", persona="developer")["ask"]["id"]
        row = f'[data-key="ask:{aid}"]'
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("the ask says nothing delivers it by itself, dark and wide")
        self.channel(has(row, "No automatic delivery"), "the ask, waiting")
        self.step("Give it an inbox: shown once")
        b.type("#ak-inbox-place", MACHINE)
        b.click('[data-key="ask-inbox-new"]', what="Give it an inbox")
        b.wait(has(".ak-inbox-once", "Shown once"), "the token, shown once")
        shown = b.eval("document.querySelector('.ak-inbox-once pre').textContent")
        token = re.search(r"RIHMA_ASK_TOKEN=(xq_\S+)", shown).group(1)
        self.assertIn("rihma_ask_poller.py", shown)
        b.click('[data-key="ask-inbox-copy"]', what="Copy the token and command")
        tid = ask_inbox.listed(self.factory)[0]["id"]
        b.wait(has(f'[data-key="ask-inbox:{tid}"]', "never fetched"), "never fetched yet")
        self.assertIn("platform-wide", b.eval(f"document.querySelector('[data-key=\"ask-inbox:{tid}\"]').textContent"))
        self.fits()
        self.step("the poller fetches and answers")
        status, out = self.door("/i/v1/asks", {}, token)
        self.assertEqual((status, [a["ask"] for a in out["asks"]]), (200, [aid]))
        self.channel(has(row, "fetched by its inbox"), "the ask, fetched by its inbox")
        status, _ = self.door("/i/v1/asks/answer", {"project": p.pid, "ask": aid, "answer": "2 failures in test_gpu"},
                              token)
        self.assertEqual(status, 200)
        self.channel(has(row, "2 failures in test_gpu"), "the answer back in the ask")
        self.step("Revoke")
        b.click(f'[data-key="ask-inbox-revoke:{tid}"]', what="Revoke")
        self.toast("revoked", "the inbox token revoked")
        self.assertIn(self.door("/i/v1/asks", {}, token)[0], (401, 403))
        self.step("Settings > Machines, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.go("#/settings", "!!document.querySelector('.mc-holder [data-key=\"ask-inbox-new\"]')",
                "the inbox block in Settings")
        self.assertIn(tid, b.eval("document.querySelector('.mc-holder').textContent"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
