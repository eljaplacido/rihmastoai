"""The coverage strip pinned to Home, in a real browser (FR-GRV3-AC-6, M-224): headless Chrome over the DevTools
protocol, on a game-shaped project (tests/graph_map_fixture.py).

A product owner groups the project's map by area and presses Pin to Home. Home's Knowledge graph widget draws the
compact coverage strip: at most five rows, the biggest gap first (the busy scripts area with nothing captured), no
Moved or Failed checks columns. A row's Fix shows what Rihma does before it runs and applies on Confirm, signed; a
row's name opens the map in that grouping with the cluster's panel open. Ask Rihma's "put the area coverage of Trail
game on my Home" offers the same widget as a layout edit with a preview; kept, it adds a second widget with its own
slice and the one pinned from the map keeps its own. Dark and light at 1440 and 390 pixels:
nothing scrolls sideways and every control has a name. No console error, failed request or Content-Security-Policy
violation at any step.

It reuses the browser driver of tests/test_ui_drive.py and is skipped when Chrome is missing. Not run by the
builder: the integrator runs it.
"""

import contextlib
import json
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
from kernel.graph_view import parse_filters, project_view  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

FITS = graph_ui.FITS
NAMED = graph_ui.NAMED
WIDGET = "#grid .widget[data-type=\"graph\"] .gv-widget"
ROWS = f"[...document.querySelectorAll('{WIDGET} .gc-strip tbody tr')]"


class GraphWidgetUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-graph-widget-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        case = SimpleNamespace(new=lambda mode="mixed", title="Equipment loans": cls.factory.new_project(
            title, mode=mode, maturity="demo"))
        cls.game = rich(case)
        clusters = project_view(cls.game, parse_filters({"cluster": "area"}))["clusters"]
        cls.scripts = next(c for c in clusters if c["key"] == "apps/game/scripts")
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
        self.browser = Browser(self.chrome, self.tmp / "chrome-widget")
        self.addCleanup(self.browser.close)

    step = graph_map_ui.GraphMapUiTest.step                   # the same checks after every step
    sign_in = graph_map_ui.GraphMapUiTest.sign_in             # the product owner, as on the map

    def graph_widgets(self) -> list:
        """The Knowledge graph widgets of every layout kept on disk, in their order on Home."""
        found = []
        for path in sorted(Path(self.server.layouts_dir).rglob("*.json")):
            layout = json.loads(path.read_text(encoding="utf-8")).get("layout") or {}
            found += [w for w in layout.get("widgets") or [] if w.get("type") == "graph"]
        return found

    def home(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait(ROWS + ".length > 0", "the coverage strip on Home")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})

    def theme(self, mode: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=mode.capitalize(), what=f"{mode} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === '{mode}'", f"the {mode} theme")

    def test_FR_GRV3_AC_6_the_strip_pinned_to_home_with_each_rows_fix_and_way_to_the_map(self):
        b, pid = self.browser, self.game.pid
        self.step("sign in")
        self.sign_in()

        self.step("pin the map grouped by area")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/graph?cluster=area"})
        b.wait("!!document.querySelector('#graph[data-drawn]')", "the graph by area")
        b.click('#graph [data-control="graph_pin"]', what="Pin to Home")
        b.wait("(document.querySelector('#status .toast') || {}).textContent.includes('pinned')", "the pinned toast")

        self.step("Home shows the strip, biggest gap first")
        self.home()
        rows = b.eval(ROWS + ".map((tr) => tr.dataset.cluster)")
        self.assertLessEqual(len(rows), 5)
        self.assertEqual(rows[0], self.scripts["id"])
        heads = b.eval(f"[...document.querySelectorAll('{WIDGET} .gc-strip thead th')].map((x) => x.textContent)")
        self.assertEqual(heads, ["Cluster", "Records", "Tested", "Issues", "Missing"])
        self.assertIn("Open in the Knowledge graph", b.eval(f"document.querySelector('{WIDGET}').textContent"))

        self.step("a row's Fix is shown first and applied on Confirm")
        b.click(f"{WIDGET} .gc-strip button[data-control=graph_fix]", what="the scripts row's Fix")
        b.wait("!!document.querySelector('#modal .gf-confirm')", "the fix shown before it runs")
        b.click("#modal button.primary", text="Confirm", what="Confirm")
        b.wait("(document.querySelector('#status .toast') || {}).textContent.includes('applied')", "the applied toast")
        applied = self.game.ledger().of_kind("fix_applied")
        self.assertEqual([r["event"]["payload"]["fix"] for r in applied], ["graph.active_uncaptured"])

        self.step("a row's name opens its cluster on the map")
        self.home()
        b.click(f"{WIDGET} .gc-strip tbody tr button.linkish", text="apps/game/data", what="the data area's row")
        b.wait("location.hash.includes('/graph?') && location.hash.includes('cluster=area') && location.hash.includes('expand=')"
               " && (document.querySelector('#gv-c-h') || {}).textContent === 'apps/game/data'", "the cluster's panel")

        self.step("Ask Rihma offers the same widget, with a preview")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#assistant-fab')", "Ask Rihma's button")
        b.click("#assistant-fab", what="Ask Rihma")
        b.type("#as-q", "Put the area coverage of Trail game on my Home")
        b.click("#as-send", what="Send")
        b.wait("!!document.querySelector('#as-log .prop button')", "the layout proposal")
        said = b.eval("document.querySelector('#as-log .msg.bot:last-of-type').textContent")
        self.assertIn("apps/game/scripts", said)

        self.step("confirming the chat's pin adds its own widget and keeps the one pinned from the map")
        older = [w["filter"] for w in self.graph_widgets()]
        self.assertEqual(len(older), 1)
        b.click("#as-log .prop button", text="Preview", what="Preview the layout edit")
        b.wait("!document.querySelector('#preview-bar').hidden", "the preview bar")
        self.assertEqual(b.eval(f"document.querySelectorAll('{WIDGET}').length"), 2)
        b.click('[data-key="preview:keep"]', what="Keep")
        b.wait("document.querySelector('#preview-bar').hidden", "the preview kept")
        kept = [w["filter"] for w in self.graph_widgets()]
        self.assertEqual(kept[0], older[0])                                  # the map's pin keeps its own slice
        self.assertEqual(kept[1], {"project": pid, "query": "cluster=area", "name": "Trail game by area"})
        if not b.eval("document.querySelector('#assistant').hidden"):
            b.click("#as-close", what="close Ask Rihma")

        for mode in ("light", "dark"):
            for px in (1440, 390):
                self.step(f"{mode} {px}")
                self.width(1440)
                self.theme(mode)
                self.width(px)
                self.home()
                self.assertTrue(b.eval(FITS), f"scrolls sideways ({mode} {px})")
                self.assertEqual(b.eval(NAMED), [], f"a control without a name ({mode} {px})")
        self.width(1440)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
