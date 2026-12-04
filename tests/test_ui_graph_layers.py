"""Ask Rihma's layers of the Knowledge graph, in a real browser (FR-GRV3-AC-6, M-222): headless Chrome over the
DevTools protocol, on a game-shaped project (tests/graph_map_fixture.py).

A product owner asks "show only the game's own rules in the graph" and presses Take me there: the address ends
with ``layers=native``, the filter panel's Layers (``fieldset[data-control=graph_layers]``) has only the project's
own rules and findings ticked and is highlighted, and the map draws only the native layer's nodes (project rules,
open findings and the test files they name). Dark and light at 1440 and 390 pixels: the same route ticks the same
layer, nothing scrolls sideways and every control has a name. No console error, failed request or
Content-Security-Policy violation at any step.

It reuses the browser driver of tests/test_ui_drive.py and is skipped when Chrome is missing. Not run by the
builder: the integrator runs it.
"""

import contextlib
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_graph as graph_ui  # noqa: E402
import test_ui_graph_map as graph_map_ui  # noqa: E402
from graph_map_fixture import rich  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.graph_context import LAYER_OF  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

FITS = graph_ui.FITS
NAMED = graph_ui.NAMED
LAYERS = "fieldset[data-control=graph_layers]"
TICKED = (f"[...document.querySelectorAll('{LAYERS} input[data-key^=\"gvl:\"]')]"
          ".filter((x) => x.checked).map((x) => x.dataset.key)")
NATIVE = sorted(k for k, layer in LAYER_OF.items() if layer == "native")
ASKED = "show only the game's own rules in the graph"


class GraphLayersUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-graph-layers-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        case = SimpleNamespace(new=lambda mode="mixed", title="Equipment loans": cls.factory.new_project(
            title, mode=mode, maturity="demo"))
        cls.game = rich(case)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-layers")
        self.addCleanup(self.browser.close)

    step = graph_map_ui.GraphMapUiTest.step                   # the same checks after every step
    sign_in = graph_map_ui.GraphMapUiTest.sign_in             # the product owner, as on the map

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})

    def theme(self, mode: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=mode.capitalize(), what=f"{mode} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === '{mode}'", f"the {mode} theme")

    def ask_and_go(self) -> str:
        """Ask Rihma for the native layer from the project's page and press Take me there; the answer said."""
        b, pid = self.browser, self.game.pid
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}"})
        b.wait("!!document.querySelector('#assistant-fab, #bottombar button')", "Ask Rihma's button")
        if b.eval("document.querySelector('#assistant').hidden"):
            if b.eval("(() => { const el = document.querySelector('#assistant-fab'); return !!el && el.getBoundingClientRect().width > 0; })()"):
                b.click("#assistant-fab", what="Ask Rihma")
            else:
                b.click("#bottombar button", text="Ask Rihma", what="Ask Rihma")
        b.type("#as-q", ASKED)
        b.click("#as-send", what="Send")
        b.wait("(document.querySelector('#as-log .msg.bot:last-of-type') || {textContent: ''}).textContent"
               ".includes('own rules and findings')", "the layers answer")
        said = b.eval("document.querySelector('#as-log .msg.bot:last-of-type').textContent")
        b.click("#as-log .msg.bot:last-of-type button", text="Take me there", what="Take me there")
        b.wait(f"location.hash.endsWith('layers=native') && !!document.querySelector('#graph[data-drawn]')"
               f" && {TICKED}.length === 1", "the map with only the native layer ticked")
        return said

    def test_FR_GRV3_AC_6_take_me_there_opens_the_map_with_only_the_named_layers_ticked(self):
        b, pid = self.browser, self.game.pid
        self.step("sign in")
        self.sign_in()

        self.step("ask for the game's own rules and go there")
        said = self.ask_and_go()
        self.assertIn("the project's own rules and findings", said)
        self.assertTrue(b.eval("location.hash").endswith(f"#/p/{pid}/graph?layers=native"))
        self.assertEqual(b.eval(TICKED), ["gvl:native"])
        b.wait(f"!!document.querySelector('{LAYERS}.flash')"
               f" || (document.activeElement && document.activeElement.closest('{LAYERS}') !== null)",
               "the Layers highlighted", timeout=5)

        self.step("the map draws only the native layer")
        if not b.eval("!!document.querySelector('#graph .gv-map')"):
            b.click('#graph [data-control="graph_mode"] .seg-b', text="Map", what="Map")
        b.wait("!!document.querySelector('#graph .gv-map .gv-n')", "the map's nodes")
        kinds = sorted(set(b.eval("[...document.querySelectorAll('#graph .gv-map .gv-n')].map((g) => g.dataset.kind)")))
        self.assertTrue(kinds, "no node drawn")
        self.assertEqual([k for k in kinds if k not in NATIVE], [], f"a node of another layer: {kinds}")

        for mode in ("light", "dark"):
            for px in (1440, 390):
                self.step(f"{mode} {px}")
                self.width(1440)
                self.theme(mode)
                self.width(px)
                self.ask_and_go()
                self.assertEqual(b.eval(TICKED), ["gvl:native"], f"the layers ticked ({mode} {px})")
                self.assertTrue(b.eval(FITS), f"scrolls sideways ({mode} {px})")
                self.assertEqual(b.eval(NAMED), [], f"a control without a name ({mode} {px})")
        self.width(1440)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
