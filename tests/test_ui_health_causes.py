"""FR-HLT1-AC-7 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A fixture home with two projects: Loans, an attached repository whose secret scan found a real-shaped key in its
source (a value that needs a look) and whose other suggested checks are off; and Rooms, a new project with no check
on at all. The Health page shows the headline by realness, the cause board and the Health map with a row for each
project; a map cell opens the Explain drawer, which says what it means and lists the hits by file; marking the file
a fixture moves it to "judged not secret"; a missing check says so and Rihma's fix turns it on with one
confirmation; the project's Health tab shows its now-vs-target strip and opens Explain from its link. After every
step: no console error, failed request or CSP violation, every control named, nothing wider than the screen.
Skipped without Chrome or git. Values that look like credentials are built from parts.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.store import Factory  # noqa: E402

KEY = "AKIA" + "QWERTYUIOPASDF12"


def q(text: str) -> str:
    return json.dumps(text)


class HealthCausesUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is not installed")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-health-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        repo = git_repo(self.tmp / "loans", {"README.md": "# Loans\n", "settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.loans = attached(self.factory, repo, "Loans")
        cstore.enable(self.loans, "secrets", person=PERSON, persona="developer")
        cstore.run(self.loans, "secrets", person=PERSON, persona="developer")
        self.rooms = self.factory.new_project("Rooms", mode="mixed", maturity="demo")
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def open(self, route: str, ready: str, what: str) -> None:
        b = self.browser
        b.eval(f"location.hash = {q(route)}")
        b.wait(ready, what, timeout=40)

    def drawer(self, text: str, what: str) -> None:
        self.browser.wait("(() => { const d = document.querySelector('#td-drawer'); return !!d && d.open && "
                          f"d.textContent.includes({q(text)}); }})()", what, timeout=40)

    def cell(self, title: str, column: int) -> str:
        """A selector for one cell of the Health map: the row whose header says ``title``, its ``column``-th cell."""
        b = self.browser
        n = b.eval("[...document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-r')].findIndex((r) => "
                   f"(r.querySelector('.nvs-row') || {{}}).textContent === {q(title)})")
        self.assertGreater(n, 0, f"a row for {title}")
        return f"#hl-map-grid .nvs-grid .nvs-r:nth-child({n + 1}) .nvs-cell:nth-of-type({column})"

    def test_FR_HLT1_AC_7_the_health_page_by_cause_the_map_explain_a_mark_and_a_fix_in_chrome(self):
        b, loans, rooms = self.browser, self.loans.pid, self.rooms.pid
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the health page by cause")
        self.open("#/health", "!!document.querySelector('#hl-causes-list') && !!document.querySelector('#hl-map-grid .nvs-grid')",
                  "the Health page with its causes and map")
        self.assertIn("needs a look", b.eval("document.querySelector('#hl-failing').textContent"))
        causes = b.eval("[...document.querySelectorAll('#hl-causes-list .hl-cause')].map((c) => c.dataset.key)")
        self.assertIn("hl-cause:secrets_look", causes)
        self.assertIn("hl-cause:target_gap", causes)
        self.assertIn("hl-cause:no_code", causes)                            # Rooms: no code yet, said once
        rows = b.eval("[...document.querySelectorAll('#hl-map-grid .nvs-row')].map((r) => r.textContent)")
        self.assertEqual(sorted(rows), ["Loans", "Rooms"])                   # populated for every project
        states = b.eval("[...document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-cell')].map((c) => c.dataset.state)")
        self.assertIn("look", states)
        self.assertIn("gap", states)
        self.assertIn("unavailable", states)
        rooms_cells = b.eval("[...document.querySelectorAll('#hl-map-grid .nvs-r')].filter((r) => (r.querySelector("
                             "'.nvs-row') || {}).textContent === 'Rooms').map((r) => r.textContent).join(' ')")
        self.assertIn("no code yet", rooms_cells)                            # missing data says so, in words
        self.step("a map cell opens its explain drawer")
        look = b.eval("[...document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-cell')].findIndex((c) => "
                      "c.dataset.state === 'look')")
        b.eval(f"document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-cell')[{look}].click()")
        self.drawer("settings.py", "the Explain drawer with the file to look at")
        self.assertIn("A value that may be a real key", b.eval("document.querySelector('#td-drawer').textContent"))
        self.assertTrue(b.eval("!!document.querySelector('#td-drawer .hx-file.r-look')"))
        self.step("mark the file a fixture")
        b.type("#hx-reason", "a demo key from the course material")
        b.click('[data-key="td:hx-fixture"], [data-key="hx-fixture"]', what="Mark ticked as fixtures")
        b.wait("!!document.querySelector('#td-drawer .hx-file.r-noise')", "the file judged not secret", timeout=40)
        self.assertIn("marked a fixture by", b.eval("document.querySelector('#td-drawer .hx-file').textContent"))
        b.key("Escape", 27)
        b.wait("!document.querySelector('#td-drawer') || !document.querySelector('#td-drawer').open", "the drawer closed")
        self.step("a missing check says so and Rihma's fix turns it on")
        self.open("#/home", "!!document.querySelector('#main')", "away")
        self.open("#/health", "!!document.querySelector('#hl-causes-list')", "the Health page again")
        b.click('[data-key="hl-cause:target_gap"] details summary', what="the projects the gap reaches")
        self.assertIn("Loans", b.eval("document.querySelector('[data-key=\"hl-cause:target_gap\"]').textContent"))
        before = b.eval("document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-cell[data-state=\"gap\"]').length")
        fix = b.eval("(document.querySelector('[data-key^=\"hl-cause-fix:health.enable.\"]') || {}).dataset?.key")
        self.assertTrue(fix, "a fix button on the missing checks")
        b.click(f'[data-key="{fix}"]', what="Rihma's fix")
        b.wait("!!document.querySelector('[data-key=\"fx-confirm\"]')", "the one confirmation")
        b.click('[data-key="fx-confirm"]', what="Apply")
        b.wait(f"document.querySelectorAll('#hl-map-grid .nvs-grid .nvs-cell[data-state=\"gap\"]').length < {before}",
               "fewer missing checks", timeout=40)
        self.step("the project's health tab: strip and explain from its link")
        self.open(f"#/p/{loans}/checks?explain=ci", "!!document.querySelector('#hl-strip-tiles .nvs-tile')", "Loans' strip")
        self.drawer("(ci)", "Explain opened from the link")
        self.assertIn("What to do", b.eval("document.querySelector('#td-drawer').textContent"))
        b.key("Escape", 27)
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{rooms}/checks", "(document.querySelector('#hl-strip-tiles') || {}).textContent?.includes("
                  "'no code yet')", "Rooms' Health tab says it has no code yet")
        self.open(f"#/p/{loans}/checks", "!!document.querySelector('[data-key=\"check:secrets\"] .hl-cause-line')",
                  "Loans' Health tab, narrow")
        self.assertIn("judged not real", b.eval("document.querySelector('[data-key=\"check:secrets\"]').textContent"))
        self.step("done")


if __name__ == "__main__":
    unittest.main()
