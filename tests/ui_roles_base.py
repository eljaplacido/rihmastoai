"""A browser test case on a copy of the demo home with the project's own epics (tests/epic_fakes.py), for the role
views, the linked epic hierarchy and the briefing's commits outside a session (tests/test_ui_roles_views.py,
tests/test_ui_epics_hierarchy.py, tests/test_ui_devbrief_commits.py). Headless Chrome over the DevTools protocol
(tests/test_ui_drive.py); every step is checked for console errors, failed requests and CSP violations."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from acc_fakes import WEBHOOK, copy_home, demo_home, pid_of
from epic_fakes import own_scan
from test_ui_drive import Browser, QuietRunner, find_chrome

from cockpit.server import make_server
from kernel.store import Factory

NAME = "Pia Product"
READY = ("!!document.querySelector('.view-body') && document.querySelector('.view-body').dataset.view === '{v}'"
         " && !document.querySelector('.view-body [aria-busy=\"true\"]')")


class RolesUiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed to build the demo home")
        demo_home()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-roles-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes"),
                                               "GNOMON_CMD": str(self.tmp / "no-such-gnomon")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(copy_home(self.tmp))
        self.webhook = pid_of(self.factory, WEBHOOK)
        self.project = self.factory.project(self.webhook)
        own_scan(self.project)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)

    def step(self, name: str) -> None:
        b = self.browser
        if b.step != "start":
            b.eval("1")
            time.sleep(0.3)
            self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
            self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
        b.step = name

    def sign_in(self, persona: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#grid')",
               "the signed-in page")
        self.persona(persona, name=True)

    def persona(self, persona: str, *, name: bool = False) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        if name:
            b.eval("document.querySelector('#person').value = ''; true")
            b.type("#person", NAME)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")

    def go(self, hash_: str, ready: str, what: str) -> None:
        to = json.dumps(hash_)
        self.browser.eval(f"window.__goFrom = location.hash === {to} ? null : document.querySelector('.view-body');"
                          f" location.hash = {to}; true")
        self.browser.wait("(!window.__goFrom || document.querySelector('.view-body') !== window.__goFrom)"
                          f" && ({ready})", what)
        time.sleep(0.3)

    def text(self, selector: str) -> str:
        return self.browser.eval(f"(document.querySelector({json.dumps(selector)}) || {{}}).textContent || ''")

    def has(self, selector: str) -> bool:
        return bool(self.browser.eval(f"!!document.querySelector({json.dumps(selector)})"))

    def ask(self, question: str) -> str:
        """Ask Rihma ``question`` on the page shown; the answer's text."""
        b = self.browser
        if not b.eval("!document.querySelector('#assistant').hidden"):
            b.click("#assistant-fab", what="Ask Rihma")
        n = b.eval("document.querySelectorAll('.msg.bot').length")
        b.eval(f"document.querySelector('#as-q').value = {json.dumps(question)}; true")
        b.eval("document.querySelector('#as-form').requestSubmit(); true")
        b.wait(f"document.querySelectorAll('.msg.bot').length > {n}"
               " && !document.querySelector('.msg.bot:last-child .thinking')", "the answer")
        return self.text(".msg.bot:last-child")
