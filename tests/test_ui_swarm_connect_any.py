"""FR-SWM2-AC-14 in a real browser: a Codex session that cannot hear a nudge gets 'Set up Codex' (platform-wide: the
person's own ~/.codex/config.toml), signed; after it the lane reads that it hears you when it reads. Dark at 1440 px,
light at 390 px; no console error, failed request or CSP violation. Skipped when Chrome is not installed. Written for
the integrator: run with the browser suites.
"""

import datetime as dt
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import codex_rollout  # noqa: E402
from agent_connect_ui import AgentConnectUi  # noqa: E402
from swarm_fixture import now_utc  # noqa: E402

CXID = "0c0c0c0c-0000-4000-8000-000000000001"
LANE = "codex:" + CXID[:8]


class SwarmConnectAnyUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        codex_rollout(cls.agent_home, cls.folder, CXID, now_utc() - dt.timedelta(minutes=3))

    def test_FR_SWM2_AC_14_set_up_codex_writes_its_own_file_and_the_lane_hears_on_read_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        setup, row = f'[data-key="sw-setup:{LANE}"]', f'[data-key="sw-lead:{LANE}"]'
        self.sign_in()
        self.theme("dark", "Dark")
        self.open_swarm(pid, f"!!document.querySelector({setup!r})")
        b.click(setup, what="Set it up")
        self.modal_has("~/.codex/config.toml", "the file it writes")
        self.modal_has("platform-wide", "platform-wide")
        b.click('[data-key="sw-setup-act:0"]', what="Set up Codex")
        self.toast("applied", "set up")
        doc = tomllib.loads((self.agent_home / ".codex" / "config.toml").read_text(encoding="utf-8"))
        self.assertIn("rihma", doc["mcp_servers"])
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm(pid, f"(document.querySelector({row!r}) || {{}}).textContent?.includes('when it reads')")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
