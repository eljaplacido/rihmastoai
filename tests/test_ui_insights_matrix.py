"""Now vs should by perspective in a real browser (FR-INS2-AC-2).

The fixture home of tests/insights_lens_fixture.py: an adopted game and a project with no code. On the developer's
lens across projects the matrix has the eight perspectives as columns (own tests, CI/CD and maintenance first) and a
row per project, each with its commit spark and overall chip; a cell opens the drill drawer with its reason; the
table twin lists the same; "By area" keeps the area aggregate folded under it. On the game's Insights tab the rows are
the whole project and its code areas, the server's security cell names the container that runs as root. Checked at
1440 and 390 pixels: nothing scrolls sideways, every control has a name, no console error, failed request or CSP
violation. Skipped when Chrome or git is not installed. Written for the integrator: not run in the build worktree.
"""

import contextlib
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402
from test_ui_insights_lens import DRAWER, FITS, NAMED, PERSON  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

COLS = "Array.from(document.querySelectorAll('.pm-grid .nvs-col-t')).map((x) => x.textContent)"
ROWS = "Array.from(document.querySelectorAll('.pm-grid .pm-rh-t')).map((x) => x.textContent)"


class InsightsMatrixUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-matrix-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        fx.clear()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.game = fx.game(cls)
        cls.plain = fx.plain(cls)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        fx.clear()
        if cls.lanes_env is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes_env
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-matrix")
        self.addCleanup(self.browser.close)

    def check(self, where: str) -> None:
        b = self.browser
        b.eval("1")
        self.assertEqual(b.problems, [], f"console errors or failed requests during {where}")
        self.assertEqual(b.violations(), [], f"CSP violations during {where}")
        self.assertTrue(b.eval(FITS), f"{where} scrolls sideways")
        self.assertEqual(b.eval(NAMED), [], f"{where}: a control without a name")

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def test_FR_INS2_AC_2_the_matrix_by_perspective_across_projects_and_by_area_in_one(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        # across projects: the eight perspectives, the developer's first, a row per project
        self.go("#/insights?lens=developer", "document.querySelectorAll('.pm-grid .pm-rh').length === 2",
                "the matrix across projects")
        cols = b.eval(COLS)
        self.assertEqual(len(cols), 8)
        self.assertEqual(cols[:3], ["Own tests", "CI/CD", "Maintenance"])
        self.assertEqual(sorted(b.eval(ROWS)), sorted([fx.TITLE, fx.PLAIN]))
        self.assertTrue(b.eval("!!document.querySelector('.pm-grid .pm-spark')"))
        b.eval("document.querySelector('.pm-grid [data-control=insights_cell]').click()")
        b.wait(f"({DRAWER}).length > 0", "a cell's drawer")
        self.check("the matrix across projects")
        b.eval("document.querySelector('#td-drawer').close()")
        b.click(".pm-twin summary", what="As a table")
        self.assertIn(fx.TITLE, b.eval("document.querySelector('.pm-twin').innerText"))
        b.click(".lq-byarea summary", what="By area")
        b.wait("!!document.querySelector('.lq-byarea[open]')", "the area aggregate")

        # inside the game: the whole project, then its code areas
        self.go(f"#/p/{self.game.pid}/insights?lens=developer",
                "document.querySelectorAll('.pm-grid .pm-area').length > 2", "the game's areas")
        rows = b.eval(ROWS)
        self.assertEqual(rows[0], fx.TITLE)
        self.assertIn("server", rows)
        server = b.eval("(() => { const r = Array.from(document.querySelectorAll('.pm-grid .nvs-r'))"
                        ".find((x) => x.dataset.row && x.dataset.row.endsWith('server'));"
                        " return r ? r.innerText : ''; })()")
        self.assertIn("found", server)
        self.assertTrue(b.eval("!!document.querySelector('[data-key=pm-setup]')"))
        self.check("the game's areas")

        # a phone: nothing sideways
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1,
                                                    "mobile": True})
        self.go(f"#/p/{self.game.pid}/insights?lens=developer", "!!document.querySelector('.pm-grid')",
                "the matrix at 390")
        self.check("the matrix 390")


if __name__ == "__main__":
    unittest.main()
