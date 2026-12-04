"""The shared browser harness for acting on the Square's signals and themes and on Your feedback (FR-SGA1, FR-FBX1):
the game of tests/signal_fixture.py adopted with its reports collected, a cockpit served from a fixture home, a person
signed in, and the checks every page takes (no console error, failed request or CSP violation, nothing sideways, every
control named). Imported only by the tests/test_ui_* files that drive Chrome; skipped when Chrome or git is missing."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import signal_detect, signal_found, signal_sources  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"
REPORTS = "file:docs/evidence/reports.jsonl"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main input, #main select,"
         " #td-drawer[open] button, #td-drawer[open] a[href], #td-drawer[open] input, #td-drawer[open] select')"
         ".forEach((el) => { if (!el.getClientRects().length) return;"
         " const lbl = el.labels ? [...el.labels].map((l) => l.textContent.trim()).join(' ').trim() : '';"
         " const name = el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || lbl"
         " || el.textContent.trim() || el.title || el.placeholder;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading the records')"
          " ? d.innerText : ''; })()")
TOAST = "(() => { const t = document.querySelector('#status .toast'); return t ? t.textContent : ''; })()"


class SquareActsUi(unittest.TestCase):
    """A served cockpit over a fixture home with the game adopted and its reports collected."""

    tmp: Path
    factory: Any
    game: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-sga-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-11-23T12:00:00Z"))
        signal_detect.clear()
        signal_found.forget()
        cls.game = signal_fixture.adopted(cls)
        signal_sources.connect(cls.factory, cls.game, REPORTS, person=PERSON, persona="product_owner")
        cls.seed()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    @classmethod
    def seed(cls) -> None:
        """More records a test needs before the cockpit starts."""

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        if cls.lanes_env is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes_env
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self) -> None:
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def sign_in(self, persona: str = "product_owner", person: str = PERSON) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", person)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done")

    def square(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square?project={self.game.pid}"})
        b.wait("document.querySelectorAll('.sqs-sig').length > 0 && !!document.querySelector('.sqs-theme')",
               "the Square's signals and themes", 60)

    def toast(self, pattern: str) -> str:
        return self.browser.wait(f"(() => {{ const t = {TOAST}; return new RegExp({json.dumps(pattern)}).test(t) ? t : ''; }})()",
                                 f"the toast /{pattern}/")

    def close_drawer(self) -> None:
        self.browser.eval("document.querySelector('#td-drawer') && document.querySelector('#td-drawer').close()")
        time.sleep(0.3)   # the drawer empties itself on its close event, which comes a moment later

    def check(self, where: str) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during {where}")
        self.assertEqual(b.violations(), [], f"CSP violations during {where}")
        self.assertTrue(b.eval(FITS), f"{where} scrolls sideways")
        self.assertEqual(b.eval(NAMED), [], f"{where}: a control without a name")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"sga-{where.replace(' ', '-')}.png")

    def phone(self, where: str) -> None:
        b = self.browser
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1, "mobile": True})
        time.sleep(0.4)
        self.check(where + " 390")
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1,
                                                     "mobile": False})
