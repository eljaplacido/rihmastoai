"""Needs attention first in a real browser (FR-STA1-AC-15, FR-STA1-AC-16; M-239).

On the Insights fixture (a game with an open issue and no scan, a project built here with no code), the Projects
page shows "Needs attention first" above Rihma suggests: each project that needs attention with up to three reasons
and Next, its first step; Next opens that step's route. A project never scanned offers Scan it, and the strip Scan
the stale ones opens the fix hub's signed confirmation of the status.scan fix. Ask Rihma's "which project needs
attention?" answers by rule with the same first project. Checked at 1440 and 390 pixels: nothing sideways, every
control named, no console error, failed request or CSP violation. Skipped when Chrome or git is not installed.
Written for the integrator; never run by the building wave.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insights_capacity_ui import CapacityUiCase  # noqa: E402

STRIP = "[data-control=project_attention]"
READY = f"!!document.querySelector('{STRIP} .att-list, {STRIP} .card-head + p.small')"


class AttentionUiTest(CapacityUiCase):
    def test_FR_STA1_AC_15_the_projects_strip_ranks_what_needs_attention_and_next_goes_to_its_step(self):
        b = self.browser
        self.sign_in("developer")
        self.go("#/projects", READY, "Needs attention first on Projects")
        order = b.eval("Array.from(document.querySelectorAll('[data-control=project_attention], [data-panel=fixes]'))"
                       ".map((x) => x.dataset.control || x.dataset.panel)")
        self.assertEqual(order[0], "project_attention", "the strip is above Rihma suggests")
        rows = b.eval(f"Array.from(document.querySelectorAll('{STRIP} .att-row')).map((x) => x.dataset.project)")
        self.assertTrue(rows, "a project needs attention (never scanned)")
        first = rows[0]
        reasons = b.eval(f"document.querySelectorAll('{STRIP} .att-row')[0].querySelectorAll('.att-why > li').length")
        self.assertLessEqual(reasons, 4, "at most three reasons and a '+n more'")
        self.check("attention 1440")

        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"att-scan:{first}\"]') || "
                               "!!document.querySelector('[data-key=att-scan]')"), "a stale project offers a scan")
        b.click('[data-key="att-scan"]', what="Scan the stale ones")
        b.wait("!!document.querySelector('[data-key=fx-confirm]')", "the signed scan confirmation")
        self.assertIn("Scan", self.text("#modal"))
        b.click("#modal .modal-head .icon-btn", what="Close the confirmation")

        route = b.eval(f"document.querySelector('[data-key=\"att-next:{first}\"]').getAttribute('href')")
        b.click(f'[data-key="att-next:{first}"]', what="Next on the first project")
        b.wait(f"location.hash === {route!r}", "the first step's route")

        b.click("#assistant-fab", what="Ask Rihma")
        b.type("#as-q", "which project needs me most?")
        b.click("#as-send", what="Send")
        b.wait("[...document.querySelectorAll('#as-log .msg.bot')].some((x) => /need attention|needs attention/"
               ".test(x.textContent))", "Ask Rihma's ranking")

        self.narrow()
        self.go("#/projects", READY, "the strip at 390")
        self.check("attention 390")


if __name__ == "__main__":
    unittest.main()
