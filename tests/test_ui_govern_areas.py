"""Audit or enforce on seven more views, in a real browser (FR-GVA1-AC-2, AC-5; M-065).

A fixture home holds one project built here. A developer opens its Checks, Context, Insights, Knowledge graph and
Board views and the Square for it (the AI tools view carries the agents' rules panel for a folder brought in):
each carries its area's Now vs should panel with the audit-or-enforce choice. On Checks, Enforce and apply is chosen for Health, signed: the toast says so, the mode reads the project's
own, and the change is in the project's ledger with the person's name. Checked at 1440 and 390 pixels: nothing
sideways, every control named, no console error, failed request or CSP violation.

Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402
from ui_square_acts import SquareActsUi  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import govern  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"
VIEWS = (("checks", "health"), ("context", "data"), ("insights", "insights"), ("graph", "graph"),
         ("board", "board"))   # the agents' rules panel shows where rules apply: a folder brought in


class GovernAreasUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-gva-ui-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-11-22T12:00:00Z"))
        cls.p = cls.factory.new_project("Loans", mode="assume", maturity="demo")
        govern.clear_cache()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)

    def panel(self, route: str, area: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        b.wait(f"!!document.querySelector('[data-key=\"gv-mode:{area}:enforce\"]')", f"the {area} panel on {route}", 40)

    def test_FR_GVA1_AC_5_each_view_carries_its_panel_and_health_is_enforced_signed(self):
        self.sign_in(persona="developer", person=PERSON)
        pid = self.p.pid
        for view, area in VIEWS:
            self.panel(f"#/p/{pid}/{view}", area)
            self.check(f"the {view} view with its governance panel")
        self.panel(f"#/square?project={pid}", "square")
        self.check("the Square with its governance panel")

        self.panel(f"#/p/{pid}/checks", "health")
        self.browser.click('[data-key="gv-mode:health:enforce"]', what="Enforce and apply for Health")
        self.toast("Health")
        now = govern.mode(self.factory, self.p, "health")
        self.assertEqual((now["mode"], now["scope"], now["by"]), ("enforce", "project", PERSON))
        self.browser.wait("document.querySelector('[data-key=\"gv-mode:health:enforce\"]')"
                          ".getAttribute('aria-checked') === 'true'", "Enforce marked", 20)
        self.phone("the Checks view with Health enforced")


if __name__ == "__main__":
    unittest.main()
