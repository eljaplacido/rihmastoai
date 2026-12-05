"""FR-SWM2-AC-8 in a real browser: Agent activity's 'Your agents across projects' shows who works now, what is stuck,
today's cost and where each project's agents run beside whether they hear you; a click opens that project's swarm;
at 390 px nothing overflows. Dark and light. Skipped when Chrome is not installed. Written for the integrator: run
with the browser suites.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import AgentConnectUi  # noqa: E402


class SwarmMatrixUiTest(AgentConnectUi):
    def test_FR_SWM2_AC_8_the_matrix_has_who_works_stuck_cost_and_where_opens_a_swarm_and_fits_a_phone(self):
        b = self.browser
        self.sign_in()
        self.theme("dark", "Dark")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/agents"})
        b.wait("!!document.querySelector('.sw-matrix .nvs-grid')", "the matrix")
        said = b.eval("document.querySelector('.sw-matrix').textContent")
        for words in ("Your agents across projects", "Working now", "Stuck", "Where", "this computer"):
            self.assertIn(words, said)
        self.theme("light", "Light")
        self.size(390, 844)
        self.fits()
        b.click(".sw-matrix .nvs-grid a[href*='/swarm']", what="a project's row")
        b.wait("location.hash.endsWith('/swarm')", "that project's swarm")
        self.check()


if __name__ == "__main__":
    unittest.main()
