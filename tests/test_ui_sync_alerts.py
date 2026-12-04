"""FR-SAL1 (FB-0004) in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Twelve projects hold 37 live sync alerts (one critical; the rest warnings), more than the bell lists. The bell groups
them per project, worst first; its project select still names all twelve, and choosing one whose alerts were cut
reads them; a kind chip keeps one kind; a row's Ask Rihma asks by rule for that project and Rihma answers with its
alerts and Investigate now; inside a project the bell shows only its alerts. Dark at 1440 px, light at 390 px; after
every step no console error, failed request or CSP violation, every control named, nothing wider than the screen.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_w4_base import W4UiCase, q  # noqa: E402


def alert(p, severity: str, category: str, n: int, blocking: bool = False) -> dict:
    title = p.meta.get("title") or p.pid
    return {"severity": severity, "project": p.pid, "project_title": title, "category": category, "blocking": blocking,
            "personas": ["developer"], "title": f"{category} {n} in {title}", "detail": f"what {n} says",
            "route": f"#/p/{p.pid}/checks", "ask_prompt": f"[UI focus · Sync alert] Explain {category} {n}."}


class SyncAlertsUiTest(W4UiCase):
    PREFIX = "rihma-ui-sal-"

    def fill(self) -> None:
        self.projects = [self.factory.new_project(f"Project {i:02d}", mode="mixed", maturity="demo") for i in range(12)]
        by = {p.pid: [alert(p, "warning", "ide_sync", n) for n in range(3)] for p in self.projects}
        self.shop = self.projects[0]
        by[self.shop.pid] = [alert(self.shop, "critical", "ci_cd", 0, True)] + by[self.shop.pid]
        self.last = self.projects[-1]
        self.patch("kernel.agent_drift._project_alerts", side_effect=lambda p: by.get(p.pid, []))

    def test_FR_SAL1_AC_3_every_project_in_the_filter_grouped_worst_first_in_chrome(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the bell groups the alerts per project, worst first")
        self.open_bell()
        first = b.eval("(document.querySelector('#modal .alrt-group') || {}).dataset?.key")
        self.assertEqual(first, f"alrt-group:{self.shop.pid}")
        options = b.eval("[...document.querySelectorAll('#modal [data-control=\"sync_alerts_filter\"] option')]"
                         ".map((o) => o.value)")
        self.assertEqual(len(options), 13, "All projects and every one of the twelve, past the list's first 30")
        self.assertIn(self.last.pid, options)
        self.assertIn("(37)", self.text('#modal [data-key="alrt-project"] option'))
        self.step("a project whose alerts were cut is read when chosen")
        b.eval("(() => { const s = document.querySelector('#modal [data-key=\"alrt-project\"]'); "
               f"s.value = {q(self.last.pid)}; s.dispatchEvent(new Event('change')); }})()")
        b.wait(f"!!document.querySelector('#modal [data-key=\"alrt-group:{self.last.pid}\"]') && "
               "document.querySelectorAll('#modal .alrt-group').length === 1", "only that project's alerts")
        self.assertIn("ide_sync 2 in Project 11", self.text("#modal .alrt-group"))
        self.step("one kind")
        b.eval("(() => { const s = document.querySelector('#modal [data-key=\"alrt-project\"]'); "
               "s.value = 'all'; s.dispatchEvent(new Event('change')); })()")
        b.click('#modal [data-key="alrt-cat:ci_cd"]', what="CI/CD & Health")
        b.wait("document.querySelectorAll('#modal .alrt-row').length === 1", "only the CI alert")
        self.step("a row's Ask Rihma asks by rule for its project")
        b.click(f'#modal [data-key="alrt-ask:{self.shop.pid}:ci_cd"]', what="Ask Rihma on the CI alert")
        b.wait("[...document.querySelectorAll('.msg.bot')].some((m) => m.textContent.includes('ci_cd 0 in Project 00')"
               " && m.textContent.includes('Investigate Project 00 now'))", "Rihma's answer and Investigate now",
               timeout=40)
        b.click("#as-close", what="Close Ask Rihma")
        self.step("inside a project only its alerts, light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.last.pid}/overview", "!!document.querySelector('#main')", "Project 11")
        self.open_bell()
        b.wait("document.querySelectorAll('#modal .alrt-row').length === 3", "its three alerts", timeout=40)
        self.assertFalse(b.eval("!!document.querySelector('#modal [data-key=\"alrt-project\"]')"))
        self.close_modal()
        self.step("done")


if __name__ == "__main__":
    unittest.main()
