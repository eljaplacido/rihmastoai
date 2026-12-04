"""FR-PFL1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Four attached projects: one scanned today, one scanned nine days ago, one never scanned, one scanned yesterday that a
person acted on since. Home's Portfolio widget (on the business lens by default) lists them worst first, the never
scanned one hatched "not measured", the old one's scan age a warning; its rows open the project; Scan the 3 stale
projects scans every stale row (the scan fix for the never scanned and the old one, with one signature, and the one a
person acted on by its own scan: a project_scanned record each, signed by the person). The list view shows the top rows. Dark at 1440 px, light at 390
px; after every step no console error, failed request or CSP violation, every control named, nothing wider than the
screen.
"""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import attached, git_repo  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402
from ui_w4_base import W4UiCase  # noqa: E402


class PortfolioUiTest(W4UiCase):
    PREFIX = "rihma-ui-pfl-"

    def fill(self) -> None:
        made = {}
        for title in ("Fresh", "Old", "Never", "Acted"):
            repo = git_repo(self.tmp / title.lower(), {"README.md": f"# {title}\n"})
            made[title] = attached(self.factory, repo, title)
        self.fresh, self.old, self.never, self.acted = made["Fresh"], made["Old"], made["Never"], made["Acted"]
        now = dt.datetime.now(dt.timezone.utc)
        for p, age in ((self.fresh, 0), (self.old, 9), (self.acted, 1)):
            at = (now - dt.timedelta(days=age)).strftime("%Y-%m-%dT%H:%M:%SZ")
            p.write("scans/SCAN-0001.json", {"id": "SCAN-0001", "at": at, "counts": {"backlog": 2, "done": 1},
                                             "roots": [{"path": "here", "activity": {
                                                 "here": True, "daily": [1] * 14, "unit": "commits", "recent": 7}}]})
        self.acted.log("card_moved", {"card": "C-1", "person": PERSON, "persona": "developer"})   # after its scan

    def test_FR_PFL1_AC_5_the_portfolio_on_home_and_scanning_the_stale_ones_in_chrome(self):
        b = self.browser
        self.step("sign in as a business owner")
        self.sign_in("business_owner")
        self.theme("dark", "Dark")
        self.step("the portfolio, worst first")
        self.open("#/home", "!!document.querySelector('[data-control=\"portfolio_widget\"] .pf-grid')",
                  "the Portfolio widget")
        rows = b.eval("[...document.querySelectorAll('[data-control=\"portfolio_widget\"] .nvs-row')]"
                      ".map((r) => r.textContent)")
        self.assertEqual(rows, ["Acted", "Never", "Old", "Fresh"])
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"pf-act:{self.never.pid}\"].s-not_measured')"))
        self.assertIn("not measured", self.text(f'[data-key="pf-row:{self.never.pid}"]'))
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"pf-row:{self.old.pid}\"] .nvs-cell.s-look')"))
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"pf-act:{self.fresh.pid}\"] svg')"),
                        "a sparkline of its 14 days")
        self.step("Scan the stale projects, signed once")
        b.click('[data-control="portfolio_scan"]', text="Scan the 3 out-of-date projects", what="Scan the 3 out-of-date projects")
        b.wait("[...document.querySelectorAll('.toast, [role=\"status\"]')].some((t) => "
               "t.textContent.includes('Scanning'))", "the scan said", timeout=60)
        for p in (self.old, self.never, self.acted):
            b.wait(f"!!document.querySelector('[data-key=\"pf-row:{p.pid}\"]')", "the row again", timeout=60)
            rec = self.factory.project(p.pid).ledger().of_kind("project_scanned")
            self.assertTrue(rec, f"{p.meta['title']} scanned")
            self.assertEqual(rec[-1]["event"]["payload"]["person"], PERSON)
        self.assertFalse(self.factory.project(self.fresh.pid).ledger().of_kind("project_scanned"),
                         "a fresh project is not scanned")
        self.step("a row opens its project, light and narrow")
        self.theme("light", "Light")
        self.narrow()
        b.click(f'[data-key="pf-row:{self.fresh.pid}"] .nvs-row', what="Fresh")
        b.wait(f"location.hash.startsWith('#/p/{self.fresh.pid}/overview')", "Fresh's overview")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
