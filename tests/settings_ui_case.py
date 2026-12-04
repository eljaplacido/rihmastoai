"""The browser case the Settings cards' tests share (tests/test_ui_team_settings.py, tests/test_ui_remote_access.py):
headless Chrome over the DevTools protocol, as tests/test_ui_drive.py drives it, a fresh home with one person named,
and the checks every step ends with (no console error, failed request or CSP violation; nothing scrolls sideways).
"""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

from factory_fakes import no_local_routing
from test_ui_drive import PERSON, Browser, QuietRunner, find_chrome

from cockpit.server import make_server
from kernel import team as kteam
from kernel.store import Factory, FixedClock

SETTLED = "new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
THEMES = (("dark", 1440), ("dark", 390), ("light", 1440), ("light", 390))


class SettingsUiCase(unittest.TestCase):
    SHOT_PREFIX = "settings"
    PORT_ENV = "RIHMA_SETTINGS_UI_PORT"

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        patcher = no_local_routing()
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-set-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        kteam.name_solo(self.factory, PERSON)
        self.before_server()
        self.server, self.bootstrap = make_server(self.factory, int(os.environ.get(self.PORT_ENV) or 0),
                                                  runner=QuietRunner())
        self.with_server()
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def before_server(self) -> None:
        """What a test's home holds before the cockpit starts."""

    def with_server(self) -> None:
        """What a test sets on the server before it serves."""

    def step(self, name: str) -> None:
        if self.browser.step != "start":
            self.check()
        self.browser.step = name

    def check(self) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
        self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"{self.SHOT_PREFIX}-{b.step.replace(' ', '-')}.png")

    def sign_in(self, persona: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#grid')",
               "the signed-in page")
        b.click("#person-chip", what="the person chip")
        b.eval("document.querySelector('#person').value = ''; true")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")

    def go(self, route: str, ready: str, what: str) -> None:
        b = self.browser
        b.eval("location.hash = '#/home'; true")
        b.wait("!!document.querySelector('#grid')", "home")
        b.eval(f"location.hash = {json.dumps(route)}; true")
        b.wait(ready, what)

    def fits_everywhere(self, ready: str, what: str) -> None:
        """Settings fits dark and light at both widths: nothing scrolls sideways and no card spills."""
        b = self.browser
        for scheme, width in THEMES:
            self.step(f"{scheme} {width}")
            b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
            b.cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1,
                                                         "mobile": width < 500})
            self.go("#/settings", ready, what)
            b.wait(f"document.documentElement.dataset.theme === '{scheme}'", scheme)
            b.eval(SETTLED)
            self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0, (scheme, width))
            spills = b.eval("[...document.querySelectorAll('#main .card')].filter((c) => c.scrollWidth >"
                            " c.clientWidth + 1).map((c) => c.getAttribute('aria-labelledby'))")
            self.assertEqual(spills, [], (scheme, width, spills))
