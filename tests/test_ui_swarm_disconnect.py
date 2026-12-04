"""FR-SWM2-AC-3 in a real browser: a Cursor conversation whose folder has Rihmasto's hooks hears you live; Disconnect in
its drawer says what it removes, confirmed and signed it takes only Rihmasto's hooks out, and the lane drops to copy
only. Dark at 1440 px, light at 390 px; no console error, failed request or CSP violation. Skipped when Chrome is not
installed. Written for the integrator: run with the browser suites.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import cursor_transcript  # noqa: E402
from agent_connect_ui import AgentConnectUi  # noqa: E402

from kernel import cursor_hooks  # noqa: E402

CSID = "c0ffee00"


class SwarmDisconnectUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        cursor_transcript(cls.agent_home, cls.folder, CSID, [("1", "Wire the cart", "pending")])
        cursor_hooks.path(cls.folder).parent.mkdir(parents=True)
        cursor_hooks.path(cls.folder).write_text(json.dumps({"version": 1, "hooks": {"stop": [{"command": "echo mine"}]}}),
                                                 encoding="utf-8")
        cursor_hooks.add(cls.folder, cls.project)

    def test_FR_SWM2_AC_3_disconnect_in_the_drawer_takes_only_rihmastos_hooks_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        row = '[data-key^="sw-lead:cursor:"]'
        self.sign_in()
        self.theme("dark", "Dark")
        self.open_swarm(pid, f"!!document.querySelector({row!r})")
        self.assertIn("Hears you", b.eval(f"document.querySelector({row!r}).textContent"))
        b.click('[data-key^="sw-open:cursor:"]', what="the Cursor conversation")
        b.click('[data-key="td:sw-drawer-disconnect"]', what="Disconnect")
        self.modal_has("every other hook stays", "what it removes")
        self.fits()
        b.click('[data-key="sw-disconnect-go"]', what="Disconnect")
        self.toast("Disconnected Cursor", "disconnected")
        doc = json.loads(cursor_hooks.path(self.folder).read_text(encoding="utf-8"))
        self.assertEqual(doc["hooks"], {"stop": [{"command": "echo mine"}]})
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm(pid, f"(document.querySelector({row!r}) || {{}}).textContent?.includes('Copy only')")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
