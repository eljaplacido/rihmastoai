"""A home, a cockpit and headless Chrome for the live sync alerts, What the scan read and the portfolio browser tests
(FR-SYN1, FR-SAL1, FR-SCV1, FR-PFL1), as tests/test_ui_health_causes.py builds them. Not a test module itself.

Each case makes its projects in ``fill`` (called before the server starts) and gets ``open``, ``step``, ``sign_in``,
``theme``, ``narrow`` and ``check`` (no console error, failed request or CSP violation, every control named, nothing
wider than the screen). Skipped without Chrome or git.
"""

from __future__ import annotations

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
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import kept_answers  # noqa: E402
from kernel.store import Factory  # noqa: E402


def q(text: str) -> str:
    return json.dumps(text)


class W4UiCase(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check
    PREFIX = "rihma-ui-w4-"

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is not installed")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def fill(self) -> None:
        """Make the case's projects and records (the server is not started yet)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix=self.PREFIX)).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        kept_answers.forget_all()
        self.addCleanup(kept_answers.forget_all)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        self.fill()
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def patch(self, target: str, **kw) -> None:
        patcher = mock.patch(target, **kw)
        patcher.start()
        self.addCleanup(patcher.stop)

    def open(self, route: str, ready: str, what: str) -> None:
        if self.browser.eval(f"location.hash === {q(route)}"):
            self.browser.eval("location.hash = '#/home'")
            self.browser.wait("!!document.querySelector('#grid')", "Home")
        self.browser.eval(f"location.hash = {q(route)}")
        self.browser.wait(ready, what, timeout=40)

    def text(self, selector: str) -> str:
        return self.browser.eval(f"(document.querySelector({q(selector)}) || {{}}).textContent || ''")

    def ask(self, question: str) -> str:
        """Ask Rihma in the assistant panel and give the text of its answer."""
        b = self.browser
        if b.eval("!document.querySelector('#assistant') || document.querySelector('#assistant').hidden"):
            if b.eval("!!(document.querySelector('#assistant-fab')?.getClientRects().length)"):
                b.click("#assistant-fab", what="Ask Rihma")
            else:
                b.click("#bottombar button", what="Ask Rihma")
        n = b.eval("document.querySelectorAll('.msg.bot').length")
        b.eval(f"document.querySelector('#as-q').value = {q(question)}; true")
        b.eval("document.querySelector('#as-form').requestSubmit(); true")
        b.wait(f"document.querySelectorAll('.msg.bot').length > {n}"
               " && !document.querySelector('.msg.bot:last-child .thinking')", "Rihma's answer", timeout=40)
        return b.eval("document.querySelector('.msg.bot:last-child').textContent")

    def open_bell(self) -> None:
        b = self.browser
        b.click("#alerts-bell", what="the alerts bell")
        b.wait("!!document.querySelector('#modal [data-control=\"sync_alerts\"] .alrt-groups, "
               "#modal [data-control=\"sync_alerts\"] .note')", "the live sync alerts", timeout=40)

    def close_modal(self) -> None:
        b = self.browser
        b.key("Escape", 27)
        b.wait("!document.querySelector('#modal [data-control=\"sync_alerts\"]')", "the alerts closed")
