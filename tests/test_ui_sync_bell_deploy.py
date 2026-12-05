"""FR-SYN1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A project whose production is failing on its road and whose staging runs an older release than the latest: the bell
counts the failing one as blocking and lists both under Deploy sync and Deploy behind code, each opening the
project's destinations; Investigate this project now reads it again, signed (sync_investigated in its ledger). Dark
at 1440 px, light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import PERSON  # noqa: E402
from ui_w4_base import W4UiCase  # noqa: E402

DEPLOYED = {"summary": {"counts": {"failing": 1, "healthy": 1}, "failing": ["Production"], "line": "1 failing.", "total": 2},
            "groups": {"deployed": [
                {"id": "env:production", "label": "Production", "environment": "production", "tier": "production",
                 "state": "failing", "url": None, "last_delivery": None, "note": "the health probe answered 503",
                 "health": {}, "details": {"road": "container-app"}},
                {"id": "env:staging", "label": "Staging", "environment": "staging", "tier": "test",
                 "state": "healthy", "url": None, "note": "", "health": {}, "details": {"road": "container-app"},
                 "last_delivery": {"release": 5, "revision": "0123456789ab"}}]}}
LATEST = {"release": 7, "rev12": "abcdef123456", "state": "delivered"}


class SyncBellDeployUiTest(W4UiCase):
    PREFIX = "rihma-ui-syn-"

    def fill(self) -> None:
        self.shop = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        self.patch("kernel.destinations.view", return_value=DEPLOYED)
        self.patch("kernel.deliver.latest_release", return_value=LATEST)

    def test_FR_SYN1_AC_4_deploy_alerts_in_the_bell_and_investigate_signed_in_chrome(self):
        b, pid = self.browser, self.shop.pid
        self.step("sign in as operations")
        self.sign_in("operations")
        self.theme("dark", "Dark")
        self.step("the bell lists the deploy alerts")
        b.wait("!document.querySelector('#alerts-bell .alrt-cnt').hidden", "the bell's count", timeout=40)
        self.open_bell()
        rows = self.text("#modal [data-control=\"sync_alerts\"]")
        self.assertIn("Deploy sync", rows)
        self.assertIn("Production on container-app is failing in Shop", rows)
        self.assertIn("Deploy behind code", rows)
        self.assertIn("behind release 7", rows)
        self.assertTrue(b.eval("!!document.querySelector('#modal .alrt-row[data-blocking=\"1\"]')"))
        self.assertTrue(b.eval(f"!!document.querySelector('#modal a[href=\"#/p/{pid}/destinations\"]')"))
        self.close_modal()
        self.step("inside the project, Investigate now is signed")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{pid}/overview", "!!document.querySelector('#main')", "Shop's overview")
        self.open_bell()
        b.click('#modal [data-control="sync_alerts_investigate"]', what="Investigate this project now")
        self.browser.wait("[...document.querySelectorAll('.toast, [role=\"status\"]')].some((t) => "
                          "t.textContent.includes('Sync investigation complete'))", "the investigation said", timeout=40)
        rec = self.factory.project(pid).ledger().of_kind("sync_investigated")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["persona"], rec["critical"]), (PERSON, "operations", 1))
        self.close_modal()
        self.step("done")


if __name__ == "__main__":
    unittest.main()
