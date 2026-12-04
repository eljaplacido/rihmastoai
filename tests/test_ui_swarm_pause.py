"""FR-SWM2-AC-10 in a real browser: pause one Claude Code session from its drawer, signed with a reason; its hook
stops it at its next tool call; the roster row says 'paused by X since T'; Resume takes the pause away. Dark at
1440 px, light at 390 px; no console error, failed request or CSP violation, nothing wider than the screen. Skipped
when Chrome is not installed. Written for the integrator: run with the browser suites.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import LANE, AgentConnectUi  # noqa: E402

from kernel import ide_connect  # noqa: E402


class SwarmPauseUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        run = lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()   # noqa: E731
        with mock.patch("kernel.ide_connect._find", return_value="claude"):
            ide_connect.connect(cls.project, tool="claude", person="Aino Example", persona="developer", run=run)

    def test_FR_SWM2_AC_10_pause_stops_it_at_its_next_step_and_resume_lets_it_carry_on_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in, dark and wide")
        self.sign_in()
        self.theme("dark", "Dark")
        self.open_swarm(pid, f"!!document.querySelector('[data-key=\"sw-lead:{LANE}\"]')")
        self.step("Pause from the drawer says what happens, takes a reason, signed")
        self.open_drawer()
        b.click('[data-key="td:sw-drawer-pause"]', what="Pause")
        self.modal_has("stops before its next tool call", "what pausing does")
        b.type('[data-key="sw-pause-reason"]', "wait for the review")
        b.click('[data-key="sw-pause-go"]', what="Pause it")
        self.toast("is paused", "paused")
        self.step("its hook stops it at its next tool call")
        out = json.loads(self.hook("PreToolUse", {"session_id": "1a2b3c4d-1111-4222-8333-444455556666",
                                                  "tool_name": "Bash", "tool_input": {}}))
        self.assertIs(out["continue"], False)
        self.assertIn("wait for the review", out["stopReason"])
        self.step("the roster row says who paused it, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm(pid, f"!!document.querySelector('[data-key=\"sw-held:{LANE}\"]')")
        self.assertIn("paused by", b.eval(f"document.querySelector('[data-key=\"sw-held:{LANE}\"]').textContent"))
        self.fits()
        self.step("Resume takes the pause away")
        self.open_drawer()
        b.click('[data-key="td:sw-drawer-unpause"]', what="Resume")
        self.toast("Resumed", "resumed")
        self.assertEqual(self.hook("PreToolUse", {"session_id": "1a2b3c4d-1111-4222-8333-444455556666",
                                                  "tool_name": "Bash", "tool_input": {}}).strip(), "")
        self.check()


if __name__ == "__main__":
    unittest.main()
