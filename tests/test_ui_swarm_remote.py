"""FR-RMN1-AC-9 in a real browser (headless Chrome over the DevTools protocol): agents on other machines.

On the project's Swarm, Agents on other machines: a developer issues a pull token for gpu-box (on the machines list),
shown once with the environment and the hooks to copy, platform-wide and scoped to this project; the row says it was
never pulled; the remote hook pulls through the cockpit's intake door (as an agent there would), and the row says when
it pulled; Revoke ends it. Settings > Machines shows the same card for every project. Dark at 1440 px, light at
390 px; after every step no console error, failed request or CSP violation, every control named, nothing wider than
the screen. Written for the integrator to run; skipped when Chrome is not installed.
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_delivery_base import MACHINE, SID, DeliveryUiBase, has  # noqa: E402

from kernel import nudge_pull  # noqa: E402


class SwarmRemoteUiTest(DeliveryUiBase):
    def test_FR_RMN1_AC_9_a_pull_token_shown_once_pulled_and_revoked_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in_as("developer")
        self.theme("dark", "Dark")
        self.step("Agents on other machines, dark and wide")
        self.open_swarm()
        b.wait("!!document.querySelector('[data-key=\"sw-pull-new\"]')", "New pull token")
        self.assertIn("platform-wide", b.eval("document.querySelector('[data-id=\"sw-remote\"]').textContent"))
        self.choose("#sw-pull-m", MACHINE)
        b.click('[data-key="sw-pull-new"]', what="New pull token")
        b.wait(has(".sw-pull-once", "Shown once"), "the token, shown once")
        env = b.eval("document.querySelector('.sw-pull-once pre').textContent")
        token = re.search(r"RIHMA_PULL_TOKEN=(np_\S+)", env).group(1)
        self.assertIn("nudge_remote_hook.py", b.eval("document.querySelector('.sw-pull-once').textContent"))
        b.click('[data-key="sw-pull-copy"]', what="Copy the environment")
        row = nudge_pull.listed(self.factory)[0]
        b.wait(has(f'[data-key="sw-pull:{row["id"]}"]', "never pulled"), "never pulled yet")
        self.fits()
        self.step("the remote hook pulls")
        status, _ = self.door("/i/v1/nudges/pull", {"project": pid, "harness": "claude-code", "session": SID,
                                                    "event": "SessionStart", "cwd": "/srv/cart"}, token)
        self.assertEqual(status, 200)
        self.open_swarm()
        b.wait(has(f'[data-key="sw-pull:{row["id"]}"]', "pulled"), "the last pull")
        self.step("Revoke")
        b.click(f'[data-key="sw-pull-revoke:{row["id"]}"]', what="Revoke")
        self.toast("revoked", "the token revoked")
        self.assertIn(self.door("/i/v1/nudges/pull", {"project": pid, "harness": "claude-code", "session": SID,
                                                      "event": "Stop"}, token)[0], (401, 403))
        self.step("Settings > Machines, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.go("#/settings", "!!document.querySelector('[data-id=\"sw-remote\"]')", "the card in Settings")
        self.assertIn(row["id"], b.eval("document.querySelector('[data-id=\"sw-remote\"]').textContent"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
