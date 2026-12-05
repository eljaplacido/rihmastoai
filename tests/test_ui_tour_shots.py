"""The full tour (FR-RES1-AC-3) in a real browser (headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py): every top-level view in cockpit/ui_map.json opened on a `rihmasto demo` home (kernel/demo.py,
so no real project, person or machine shows), for each persona, light and dark at 1440 px, then a 390 px phone pass.
No view may show the error panel (heal.js's incident panel) and none may leave a console error, a failed request or a
CSP violation behind.

With ``RIHMA_UI_SHOTS=docs/screenshots/<short sha>`` each view is saved as ``<view>--<persona>--<theme>--<width>.png``,
the names tools/results_report.py indexes. The integrator runs it; it is slow (every view, four personas, two
themes). Skipped when Chrome is not installed or git is missing for the demo.
"""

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

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import roads  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402
from kernel.store import Factory  # noqa: E402

PERSON = "Aino Virtanen"
PERSONAS = ("business_owner", "product_owner", "developer", "it")
THEMES = (("light", "Light"), ("dark", "Dark"))
ERROR_PANEL = "!!document.querySelector('#main .heal-panel[data-incident]')"


class TourShotsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed to build the demo home")
        from kernel.demo import build_demo

        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-tour-")).resolve()
        try:
            build_demo(cls.tmp / "demo", echo=lambda line: None)
        except Exception:
            roads.stop_started()
            roads.rmtree(cls.tmp)
            raise
        cls.factory = Factory(cls.tmp / "demo")
        cls.pid = sorted(p.pid for p in cls.factory.projects())[0]
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None
        cls.views = [(v["id"], v["route"]) for v in ui_map()["views"]]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        roads.stop_started()
        with contextlib.suppress(OSError):
            roads.rmtree(cls.tmp)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / f"chrome-{self.id().rsplit('.', 1)[-1][:12]}")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def sign_in(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#grid')",
               "the signed-in page")

    def persona(self, persona: str) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def theme(self, mode: str, label: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=label, what=f"{label} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === {json.dumps(mode)}", f"the {mode} theme")

    def width(self, width: int, height: int, mobile: bool) -> None:
        b = self.browser
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1,
                                                     "mobile": mobile})
        b.wait(f"window.innerWidth === {width}", f"a {width} px screen")

    def open_view(self, view: str, route: str, persona: str, mode: str, width: int) -> None:
        """Open one view by its route, wait until it has drawn, and hold it to the tour's rules."""
        b = self.browser
        b.step = f"{view} as {persona}, {mode}, {width} px"
        b.eval(f"location.hash = {json.dumps(route.replace('{pid}', self.pid))}")
        b.wait("!!document.querySelector('#view-title') && !document.querySelector('#main .skeleton, #main .loading')",
               f"the {view} view")
        time.sleep(0.3)
        b.eval("1")
        self.assertFalse(b.eval(ERROR_PANEL), f"the error panel on {b.step}")
        self.assertEqual(b.problems, [], f"console errors or failed requests on {b.step}")
        self.assertEqual(b.violations(), [], f"CSP violations on {b.step}")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"{view}--{persona}--{mode}--{width}.png")

    def test_FR_RES1_AC_3_every_view_for_every_persona_light_and_dark_with_no_error_panel(self):
        self.width(1440, 900, False)
        self.sign_in()
        for persona in PERSONAS:
            self.persona(persona)
            for mode, label in THEMES:
                self.theme(mode, label)
                for view, route in self.views:
                    self.open_view(view, route, persona, mode, 1440)

    def test_FR_RES1_AC_3_every_view_on_a_390_px_phone_with_no_error_panel(self):
        self.sign_in()
        self.persona("developer")
        self.theme("light", "Light")
        self.width(390, 844, True)
        for view, route in self.views:
            self.open_view(view, route, "developer", "light", 390)


if __name__ == "__main__":
    unittest.main()
