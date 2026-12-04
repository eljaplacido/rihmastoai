"""The browser tests' shared frame for knowledge given to agents, compression findings, the capture checklist, a
project's own requirements and the map's selection (FR-CTX1-AC-9/10, FR-CAP1-AC-6, FR-SRC1-AC-11, FR-GRV2-AC-9).

Headless Chrome over the DevTools protocol (tests/test_ui_drive.py), on a home each test makes in ``build``; every
step checks no console error, failed request, Content-Security-Policy violation or sideways scroll
(tests/test_ui_graph_map.py ``step``). Skipped when Chrome is missing. Not run by the builder: the integrator runs
the tests that use it.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_graph as graph_ui  # noqa: E402
import test_ui_graph_map as graph_map_ui  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

FITS = graph_ui.FITS
NAMED = graph_ui.NAMED
PERSON = "Pia Example"


class UiCase(unittest.TestCase):
    """A cockpit on a home of its own; ``build(cls)`` fills it and keeps what the test needs on the class."""

    folder = "rihma-ui-ckg-"

    @classmethod
    def build(cls) -> None:  # pragma: no cover - each test's own
        raise NotImplementedError

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix=cls.folder)).resolve()
        cls.lanes = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")          # never the user's own lanes
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.case = SimpleNamespace(factory=cls.factory, tmp=cls.tmp,
                                   new=lambda mode="mixed", title="Equipment loans", maturity="demo":
                                   cls.factory.new_project(title, mode=mode, maturity=maturity))
        cls.build()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        if cls.lanes is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)

    step = graph_map_ui.GraphMapUiTest.step         # no console error, failed request, CSP violation or sideways scroll

    def sign_in(self, persona: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done")

    def go(self, route: str, ready: str, what: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#grid')", "Home")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        b.wait(ready, what)

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})

    def theme(self, mode: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=mode.capitalize(), what=f"{mode} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === '{mode}'", f"the {mode} theme")

    def toast(self, words: str) -> str:
        return self.browser.wait(f"(() => {{ const t = [...document.querySelectorAll('#status .toast')]"
                                 f".map((x) => x.textContent).join(' '); return t.includes({words!r}) && t; }})()",
                                 f"the toast '{words}'")

    def every_look(self, route: str, ready: str, what: str, check: Any = None) -> None:
        """Dark and light at 1440 and 390 pixels: the view draws, fits and names every control."""
        b = self.browser
        for mode in ("light", "dark"):
            self.width(1440)
            self.theme(mode)
            for px in (1440, 390):
                self.step(f"{mode} {px}")
                self.width(px)
                self.go(route, ready, what)
                if check:
                    check(mode, px)
                self.assertTrue(b.eval(FITS), f"scrolls sideways ({mode} {px})")
                self.assertEqual(b.eval(NAMED), [], f"a control without a name ({mode} {px})")
        self.width(1440)
