"""The shared start of the parity browser tests (tests/test_ui_parity_ops.py, test_ui_setup_more.py,
test_ui_choices_chat.py, test_ui_write_sweep.py): headless Chrome over the DevTools protocol as tests/test_ui_drive.py,
a cockpit on a temporary home, and Ask Rihma's panel driven by typing and Confirm. Not a test module itself."""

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

import test_ui_itops  # noqa: E402  (its persona switch; a module, so its own tests do not run here)
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory  # noqa: E402

NAME = "Aino Example"
LAST = "document.querySelector('#as-log .msg.bot:last-child')"


class ParityUiCase(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check
    persona = test_ui_itops.ItOpsUiTest.as_persona

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def home(self, factory: Factory) -> None:
        """Seed the home before the cockpit starts (each test's own projects)."""

    def make_factory(self) -> Factory:
        """The home the cockpit serves: a new one by default."""
        return Factory(self.tmp / "home")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-parity-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        lanes = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})   # never the user's ~/gf-lanes
        lanes.start()
        self.addCleanup(lanes.stop)
        isolated_routing(self, self.tmp)
        self.factory = self.make_factory()
        self.home(self.factory)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def open(self, route: str, ready: str, what: str) -> None:
        if self.browser.eval(f"location.hash === {json.dumps(route)}"):
            self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
            self.browser.wait("!!document.querySelector('#grid')", "Home")
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def ask(self, question: str) -> str:
        """Type the question into Ask Rihma and wait for the answer; its text."""
        b = self.browser
        if not b.eval("!document.querySelector('#assistant').hidden"):
            if b.eval("!!(document.querySelector('#assistant-fab')?.getClientRects().length)"):
                b.click("#assistant-fab", what="Ask Rihma")
            else:
                b.click("#bottombar button", what="Ask Rihma")
        n = b.eval("document.querySelectorAll('.msg.bot').length")
        b.eval(f"document.querySelector('#as-q').value = {json.dumps(question)}; true")
        b.eval("document.querySelector('#as-form').requestSubmit(); true")
        b.wait(f"document.querySelectorAll('.msg.bot').length > {n}"
               " && !document.querySelector('.msg.bot:last-child .thinking')", "the answer")
        return b.eval(f"({LAST} || {{textContent: ''}}).textContent")

    def confirm(self) -> str:
        """Confirm the last answer's proposal; the words it ends with."""
        b = self.browser
        b.click(f"#as-log .msg.bot:last-child [data-key$=':ok']", what="Confirm")
        b.wait(f"({LAST} || {{textContent: ''}}).textContent.includes('Confirmed')", "the proposal confirmed")
        return b.eval(f"({LAST} || {{textContent: ''}}).textContent")

    def records(self, project, kind: str) -> list[dict]:
        return [r["event"]["payload"] for r in self.factory.project(project.pid).ledger().records()
                if r["event"]["kind"] == kind]
