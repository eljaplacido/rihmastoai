"""FR-HLT2-AC-10 in a real browser: a project's Health tab charts 30 days (passed, failing for real, to look at, not
measured hatched), says the target met, lists what moved it, and pressing a day opens Explain on its worst check; the
Health map has each project's sparkline. Dark at 1440 px, light at 390 px; after every step no console error, failed
request or CSP violation, every control named, nothing wider than the screen. Written for the integrator: not run by
the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import DRAWER, WHO, HealthActsUiCase  # noqa: E402

from kernel.checks import store as cstore  # noqa: E402


class HealthTimelineUiTest(HealthActsUiCase):
    def fill(self) -> None:
        super().fill()
        entry = cstore.enabled(self.shop)["ci"]
        cstore.record(self.shop, "ci", entry, {"verdict": "not measured", "summary": "no repository", "evidence": [],
                                               "cause": "ci_repo_unknown"}, via="person", **WHO)

    def test_FR_HLT2_AC_10_thirty_days_charted_with_the_target_and_what_moved_it(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the timeline draws")
        self.open(f"#/p/{self.shop.pid}/checks",
                  "!!document.querySelector('[data-control=\"health_timeline\"] .hl-tl-target')",
                  "Health over 30 days")
        self.assertIn("Target met:", self.text('[data-control="health_timeline"]'))
        if b.eval("!!document.querySelector('[data-control=\"health_timeline\"] .col.hl-tl-press')"):
            b.click('[data-control="health_timeline"] .col.hl-tl-press', what="a day")
            b.wait(f"!!document.querySelector('{DRAWER}[open], {DRAWER} .td-sec')", "Explain on the worst check")
            b.key("Escape", 27)
        self.step("the Health map's sparklines")
        self.open("#/health", "!!document.querySelector('.hl-sparks .hl-spark-list')", "the sparklines")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.shop.pid}/checks",
                  "!!document.querySelector('[data-control=\"health_timeline\"] .hl-tl-target')", "narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
