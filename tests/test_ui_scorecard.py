"""FR-SCO1-AC-6 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Two projects with Health records (one failing, one passing, each missing a suggested check). The page loads
cockpit/static/scorecard.js as any view would and draws, from GET /api/scorecard, the matrix, one project's strip
and the table twin, dark at 1440 px and light at 390 px. Every cell shows its state by class, icon and words; the
arrow keys move between cells; a click opens the cell's evidence. After every step no console error, failed
request or CSP violation, every control named, nothing wider than the screen. Skipped without Chrome.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_scorecard import enable  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory  # noqa: E402

DRAW = """(async () => {
  const sc = await import('/static/scorecard.js');
  const core = await import('/static/core.js');
  const all = await core.api('GET', '/api/scorecard?area=health');
  const one = await core.api('GET', '/api/scorecard?area=health&project=' + %s);
  let box = document.querySelector('#sc-test');
  if (!box) { box = document.createElement('div'); box.id = 'sc-test'; document.querySelector('#main').prepend(box); }
  box.replaceChildren(sc.matrix(all, { title: 'Health' }), sc.strip(one), sc.table(all));
  return box.querySelectorAll('.nvs-grid .nvs-cell').length;
})()"""
CELLS = """[...document.querySelectorAll('#sc-test .nvs-grid .nvs-cell')].map((c) => ({
  state: c.dataset.state, icon: !!c.querySelector('svg use'), label: c.getAttribute('aria-label'),
  border: getComputedStyle(c).borderTopStyle}))"""


class ScorecardUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-scorecard-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        self.factory = Factory(self.tmp / "home")
        self.red = self.factory.new_project("Loans", mode="mixed", maturity="demo")
        self.red.path("repo.git").mkdir()     # it has code: a suggested check not on is missing (FR-HLT1)
        enable(self.red, {"tests": "failed", "secrets": "passed"})
        green = self.factory.new_project("Rooms", mode="mixed", maturity="demo")
        enable(green, {"tests": "passed", "secrets": "passed"})
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def draw(self) -> list:
        b = self.browser
        b.wait("!!document.querySelector('#main')", "the page's main area")
        self.assertGreater(b.eval(DRAW % json.dumps(self.red.pid)), 0)
        return b.eval(CELLS)

    def test_FR_SCO1_AC_6_the_matrix_strip_and_table_in_chrome_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the matrix, dark, 1440")
        cells = self.draw()
        states = [c["state"] for c in cells]
        self.assertEqual(states[:1], ["failing"])   # the failing project's row comes first
        self.assertIn("gap", states)
        self.assertTrue(all(c["icon"] and c["label"] for c in cells), cells)
        self.assertEqual({c["border"] for c in cells if c["state"] == "gap"}, {"dashed"})
        self.assertIn("Loans", b.eval("document.querySelector('#sc-test .nvs-row').textContent"))
        self.assertGreater(b.eval("document.querySelectorAll('#sc-test .nvs-tile').length"), 0)
        self.assertIn("failed", b.eval("document.querySelector('#sc-test .tbl').textContent"))
        self.step("the arrow keys move between cells")
        b.eval("document.querySelector('#sc-test .nvs-grid .nvs-cell').focus()")
        b.key("ArrowRight", 39)
        self.assertEqual(b.eval("[...document.querySelectorAll('#sc-test .nvs-grid .nvs-cell')]"
                                ".indexOf(document.activeElement)"), 1)
        b.key("ArrowDown", 40)
        self.assertEqual(b.eval("[...document.querySelectorAll('#sc-test .nvs-grid .nvs-cell')]"
                                ".indexOf(document.activeElement)"), 1 + b.eval("document.querySelectorAll("
                                                                                 "'#sc-test .nvs-col').length"))
        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.draw()
        self.step("a click opens the evidence")
        b.click("#sc-test .nvs-grid .nvs-cell", what="the first cell")
        b.wait(f"location.hash.startsWith({json.dumps('#/p/' + self.red.pid + '/checks')})", "the cell's evidence")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
