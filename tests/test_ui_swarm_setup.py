"""FR-SWM2-AC-2 in a real browser: a Claude Code session that cannot hear a nudge has 'Set it up' on its row; the
panel says how it hears you now and the numbered steps with their buttons (Connect it, signed); the Nudge composer of
a copy-only lane offers the same panel. Dark at 1440 px, light at 390 px; no console error, failed request or CSP
violation. Skipped when Chrome is not installed. Written for the integrator: run with the browser suites.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import LANE, AgentConnectUi  # noqa: E402

SETUP = f'[data-key="sw-setup:{LANE}"]'
NUDGE = f'[data-key="sw-nudge:{LANE}"]'


class SwarmSetupUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        cls.away = cls.adopt("Remote shop", cls.tmp / "gone" / "remote-shop")

    def test_FR_SWM2_AC_2_set_it_up_shows_the_steps_and_connects_it_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the composer of a copy-only lane offers Set it up")
        self.open_swarm(pid, f"!!document.querySelector({NUDGE!r})")
        b.click(NUDGE, what="Nudge")
        b.wait("!!document.querySelector('[data-key=\"sw-setup-nudge\"]')", "Set it up in the composer")
        b.click('[data-key="sw-setup-nudge"]', what="Set it up")
        b.wait("!!document.querySelector('[data-key=\"sw-setup-steps\"]')", "the steps")
        self.modal_has("Connect Claude Code", "the first step")
        self.fits()
        self.step("the row's Set it up connects it, signed")
        b.click('[data-key="sw-setup-act:0"]', what="Connect Claude Code")
        self.toast("applied", "connected")
        self.open_swarm(pid, f"!document.querySelector({SETUP!r}) || "
                             f"!document.querySelector('[data-key=\"sw-lead:{LANE}\"]').textContent.includes('Copy only')")
        self.step("an unreachable away-folder lane still offers Set it up, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm(self.away.pid, "!!document.querySelector('[data-key=\"sw-setup:away:main\"]')")
        b.click('[data-key="sw-setup:away:main"]', what="Set it up on unreachable lane")
        b.wait("!!document.querySelector('[data-key=\"sw-setup-steps\"]')", "the away steps")
        self.modal_has("On the machine the folder is on, run:", "the away command step")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
