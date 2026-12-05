"""FR-SWM2-AC-4 in a real browser: Agent activity's Connect all lists both projects and what each write touches, one
confirmation applies both in one signed batch, and the matrix has nothing left to connect. Dark at 1440 px, light at
390 px; no console error, failed request or CSP violation. Skipped when Chrome is not installed. Written for the
integrator: run with the browser suites.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import cursor_transcript  # noqa: E402
from agent_connect_ui import AgentConnectUi  # noqa: E402

ALL = '[data-key="sw-connect-all"]'


class SwarmConnectAllUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        cursor_transcript(cls.agent_home, cls.rooms, "c0ffee01", [("1", "Draw the rooms", "pending")])

    def test_FR_SWM2_AC_4_connect_all_lists_both_projects_and_applies_them_in_one_batch_dark_light_wide_narrow(self):
        b = self.browser
        self.sign_in()
        self.theme("dark", "Dark")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/agents"})
        b.wait(f"!!document.querySelector({ALL!r})", "Connect all")
        self.assertIn("2 projects", b.eval(f"document.querySelector({ALL!r}).textContent"))
        b.click(ALL, what="Connect all")
        self.modal_has("Tool loans", "the first project")
        self.modal_has("Room bookings", "the second project")
        self.modal_has("settings.local.json", "what a write touches")
        self.fits()
        b.click('[data-key="sw-all-go"]', what="Connect all in the confirmation")
        self.toast("applied", "one batch")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#grid')", "Home")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/agents"})
        b.wait("!!document.querySelector('.sw-matrix .nvs-grid')", "the matrix again")
        self.assertFalse(b.eval(f"(document.querySelector({ALL!r}) || {{textContent: ''}}).textContent"
                                ".includes('2 projects')"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
