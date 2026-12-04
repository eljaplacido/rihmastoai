"""FR-SYA1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py; M-015).

A project whose latest production release failed, whose GitHub connection test failed with its token refused, and
whose data connection test failed: the bell lists them under Deploy, GitHub and Database, the failed production
release as blocking, each row with its own next step (Open the release, Test connection) beside Open and Ask Rihma.
Dark at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_w4_base import W4UiCase  # noqa: E402

FAILED = {"release": 3, "maturity": "production", "state": "failed", "failed_step": "deploy:production",
          "reason": "the health probe answered 503", "revision": "abc1234", "steps": []}


class AlertsMoreUiTest(W4UiCase):
    PREFIX = "rihma-ui-sya-"

    def fill(self) -> None:
        self.shop = self.factory.new_project("Shop", mode="mixed", maturity="production")
        self.shop.path("releases").mkdir(parents=True, exist_ok=True)
        (self.shop.path("releases") / "3.json").write_text(json.dumps(FAILED), encoding="utf-8")
        self.shop.log("connection_tested", {"id": "github-main", "label": "GitHub (main)", "ok": False,
                                            "why": "GitHub API answered 401 Bad credentials"})
        self.shop.log("connection_tested", {"id": "orders-db", "label": "Orders database (postgres)", "ok": False,
                                            "why": "the connection was refused"})

    def test_FR_SYA1_AC_4_deploy_github_and_database_alerts_each_with_its_next_step_in_chrome(self):
        b, pid = self.browser, self.shop.pid
        self.step("sign in as IT")
        self.sign_in("it")
        self.theme("dark", "Dark")
        b.wait("!document.querySelector('#alerts-bell .alrt-cnt').hidden", "the bell's count", timeout=40)
        self.open_bell()
        rows = self.text("#modal [data-control=\"sync_alerts\"]")
        for word in ("Deploy", "GitHub", "Database", "Release 3 failed in production",
                     "GitHub refuses the token of GitHub (main)", "Orders database (postgres) did not pass its test"):
            self.assertIn(word, rows)
        self.assertTrue(b.eval("!!document.querySelector('#modal .alrt-row[data-blocking=\"1\"]')"),
                        "a failed production release blocks")
        self.assertTrue(b.eval(f"!!document.querySelector('#modal [data-key=\"alrt-next:{pid}:github\"]')"),
                        "Test connection beside the GitHub alert")
        self.close_modal()
        self.step("light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{pid}/overview", "!!document.querySelector('#main')", "Shop's overview")
        self.open_bell()
        b.click(f'#modal [data-key="alrt-next:{pid}:database"]', what="Test connection on the database alert")
        b.wait("location.hash === '#/connections'", "the connections page", timeout=20)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
