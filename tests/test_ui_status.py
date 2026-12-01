"""FR-STA1-AC-7 in a real browser (headless Chrome over the DevTools protocol): Project status and the organic board.

A project made of a main repository and a run folder kept as a part, with a Claude Code session that ran in the
main folder (tests/status_fakes.py). Never scanned, the Overview's Project status card says what is missing and
offers the scan, and Rihma suggests the same fix; Apply runs it through apply_fixes, signed. The card then shows the
status scorecard, one row per folder (the run folder's row opens its phases in the drill drawer) and what the
project's own way of working is. The Board shows the project's own work grouped by part, a card opens its source
and owner in the drawer, and Scan again works there. Dark at 1440 px, then light at 390 px; after every step no
console error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped when
Chrome is not installed.
"""

import datetime as dt
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import project_scan  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402


class StatusUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-status-")).resolve()
        now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock(now))
        cls.project, cls.main, cls.part, cls.home = sf.project(cls.factory, cls.tmp / "src")
        cls.env = mock.patch.dict(os.environ, {project_scan.SESSIONS_HOME: str(cls.home)})
        cls.env.start()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "env", None):
            cls.env.stop()
        super().tearDownClass()

    def overview(self):
        b, pid = self.browser, self.project.pid
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/overview"})
        b.wait("!!document.querySelector('.ps-card')", "the Project status card")

    def test_FR_STA1_AC_7_scan_feeds_the_status_card_and_the_board_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("never scanned: it says so and offers the fix, dark and wide")
        self.overview()
        b.wait("!!document.querySelector('.ps-card [data-empty=\"project_status\"]')", "the never-scanned state")
        said = b.eval("document.querySelector('.ps-card').textContent")
        self.assertIn("Not scanned yet", said)
        self.assertIn("Never scanned", said)
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) .fx-list')", "Rihma suggests")
        if b.eval("!document.querySelector('[data-key=\"fx:status.scan\"]') && !!document.querySelector('[data-key=\"fx-more\"]')"):
            b.click('[data-key="fx-more"]', what="Show all of Rihma's fixes")   # other areas' fixes rank first here
        b.wait("!!document.querySelector('.fx-panel:not([hidden]) [data-key=\"fx:status.scan\"]')",
               "Rihma suggests the scan")
        self.fits()
        self.step("Rihma suggests: Apply the scan")
        b.click('[data-key="fx-apply:status.scan"]', what="Apply the scan")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the confirmation")
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.toast("1 applied", "the batch said")
        scan = project_scan.latest(self.factory.project(pid))
        self.assertIsNotNone(scan)
        self.assertEqual(scan["by"]["person"], PERSON)
        self.step("the status card, populated")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/ledger"})   # away, so the Overview draws anew
        b.wait("!document.querySelector('.ps-card')", "another view")
        self.overview()
        b.wait("document.querySelectorAll('.ps-card .ps-root').length === 2", "a row per folder")
        card = b.eval("document.querySelector('.ps-card').textContent")
        for words in ("Where the work happens", "AWS CDK", "Fresh: scanned today", "Owners"):
            self.assertIn(words, card)
        self.assertEqual(b.eval("document.querySelectorAll('.ps-card .nvs-strip .nvs-cell').length"), 7)
        b.click('[data-key="ps-root:run 2"]', what="the run folder's row")
        b.wait("!!document.querySelector('#td-drawer[open]')", "the drill drawer")
        drawer = b.eval("document.querySelector('#td-drawer').textContent")
        self.assertIn("CONDITIONAL PASS", drawer)
        self.assertIn("specs/task_manifest.json", drawer)
        b.click('#td-drawer [data-key="td:close"]', what="Close the drawer")
        self.fits()
        self.step("the Board, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/board"})
        b.wait("!!document.querySelector('.ob-lane[data-group=\"run 2\"]')", "the run folder's swimlane")
        self.assertEqual(b.eval("document.querySelector('[data-control=\"board_group\"]').value"), "part")
        b.click('.ob-lane[data-group="run 2"] .ob-card', what="a card of the run folder")
        b.wait("!!document.querySelector('#td-drawer[open]')", "the card's drawer")
        drawer = b.eval("document.querySelector('#td-drawer').textContent")
        self.assertIn("specs/task_manifest.json", drawer)
        b.click('#td-drawer [data-key="td:close"]', what="Close the drawer")
        self.choose('[data-control="board_group"]', "owner")
        b.wait("!!document.querySelector('.ob-lane[data-group=\"Mira\"]')", "the swimlane of an owner")
        self.fits()
        self.step("Scan again on the Board")
        b.click('[data-key="ob:scan"]', what="Scan again")
        self.toast("Scanned", "the scan said")
        self.assertEqual(len(self.factory.project(pid).ledger().of_kind("project_scanned")), 2)
        self.check()


if __name__ == "__main__":
    unittest.main()
