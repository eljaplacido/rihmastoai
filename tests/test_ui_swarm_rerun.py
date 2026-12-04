"""FR-SWM2-AC-11 in a real browser: a check's record on the Swarm's pipeline lane opens its drawer with Re-run; it
says what runs (the same path as Health, with its persona rules), runs it signed and says the outcome. Dark at 1440 px,
light at 390 px; no console error, failed request or CSP violation. Skipped when Chrome is not installed. Written for
the integrator: run with the browser suites.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import AgentConnectUi  # noqa: E402

from kernel.checks import store as cstore  # noqa: E402


class SwarmRerunUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        cstore.enable(cls.project, "sbom", person="Aino Example", persona="developer", every="1d")
        cls.project.log("check_ran", {"check": "sbom", "outcome": "passed", "person": "Aino Example",
                                      "persona": "developer"})

    def test_FR_SWM2_AC_11_rerun_on_a_check_record_runs_it_again_and_says_so_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.sign_in()
        self.theme("dark", "Dark")
        self.open_swarm(pid, "!!document.querySelector('.tl-track[data-row=\"checks\"] .tl-m')")
        b.click('.tl-track[data-row="checks"] .tl-m', what="the check's record")
        b.wait("!!document.querySelector('[data-key=\"td:sw-rec-rerun\"]')", "Re-run in the record's drawer")
        b.click('[data-key="td:sw-rec-rerun"]', what="Re-run")
        self.modal_has("Run check sbom again", "what runs")
        self.fits()
        b.click('[data-key="sw-rerun-go"]', what="Run check sbom again")
        self.toast("sbom ran again", "the outcome")
        self.theme("light", "Light")
        self.size(390, 844)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
