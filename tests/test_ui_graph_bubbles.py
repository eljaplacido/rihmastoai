"""Cluster bubbles, a node's clusters and saved views with pinned nodes on the Knowledge graph, in a real browser
(FR-GRV3-AC-6: M-221, M-226, M-229): headless Chrome over the DevTools protocol, on a game-shaped project
(tests/graph_map_fixture.py).

A product owner collapses the map into bubbles (collapse=all, as Ask Rihma's "collapse the map" opens it): each
bubble shows its count and its ring of arcs and is named "Cluster ...: n records ..., collapsed. Press E to
expand"; E expands one in place, and a cluster's panel collapses and expands them all. A node's details show "In
clusters" chips: one switches Group by and opens that cluster's panel. A node dragged on the map is pinned in place;
a cluster is opened and the view saved; opened again from a fresh page, the view restores the cluster's panel and the
node's place. Dark and light at 1440 and 390 pixels: nothing scrolls sideways and every control has a name. No
console error, failed request or Content-Security-Policy violation at any step.

It reuses the browser driver of tests/test_ui_drive.py and is skipped when Chrome is missing. Not run by the
builder: the integrator runs it.
"""

import contextlib
import shutil
import sys
import tempfile
import threading
import time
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
BUBBLES = "[...document.querySelectorAll('#graph .gv-n.gv-bub')]"
FORD = '#graph .gv-n[data-id="rule:ford.cross"]'
PINNED = '#graph .gv-n.gv-pinned[data-id="rule:ford.cross"]'


class GraphBubblesUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-graph-bubbles-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        case = SimpleNamespace(new=lambda mode="mixed", title="Equipment loans": cls.factory.new_project(
            title, mode=mode, maturity="demo"))
        cls.game = rich(case)
        clusters = project_view(cls.game, parse_filters({"cluster": "area"}))["clusters"]
        cls.data = next(c for c in clusters if c["key"] == "apps/game/data")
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
        self.browser = Browser(self.chrome, self.tmp / "chrome-bubbles")
        self.addCleanup(self.browser.close)

    step = graph_map_ui.GraphMapUiTest.step                   # the same checks after every step
    sign_in = graph_map_ui.GraphMapUiTest.sign_in             # the product owner, as on the map

    def open(self, route: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!document.querySelector('#graph') && !!document.querySelector('#grid')", "Home")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        b.wait("!!document.querySelector('#graph[data-drawn]')", f"the map at {route}")

    def map_mode(self) -> None:
        b = self.browser
        if not b.eval("!!document.querySelector('#graph .gv-map')"):
            b.click('#graph [data-control="graph_mode"] .seg-b', text="Map", what="Map")
            b.wait("!!document.querySelector('#graph .gv-map .gv-n')", "the map")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})

    def theme(self, mode: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=mode.capitalize(), what=f"{mode} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === '{mode}'", f"the {mode} theme")

    def drag(self, selector: str, dx: int, dy: int) -> None:
        """Drag what the selector finds by (dx, dy) screen pixels, as a mouse would."""
        b = self.browser
        b.wait(f"!!document.querySelector({selector!r})", f"the element to drag ({selector})")
        b.eval(f"document.querySelector({selector!r}).scrollIntoView({{block: 'center', inline: 'center'}}); true")
        time.sleep(0.1)
        at = b.eval(f"(() => {{ const r = document.querySelector({selector!r}).getBoundingClientRect();"
                    " return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        x, y = at
        b.cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
        for k in range(1, 6):
            b.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x + dx * k / 5, "y": y + dy * k / 5,
                                               "button": "left", "buttons": 1})
        b.cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x + dx, "y": y + dy, "button": "left",
                                           "clickCount": 1})

    def test_FR_GRV3_AC_6_bubbles_expand_in_place_a_nodes_clusters_and_a_saved_view_restores_its_cluster_and_pins(self):
        b, pid, cid = self.browser, self.game.pid, self.data["id"]
        self.step("sign in")
        self.sign_in()

        self.step("the map collapsed into bubbles")
        self.open(f"#/p/{pid}/graph?cluster=area&collapse=all")
        self.map_mode()
        bubbles = b.eval(BUBBLES + ".map((g) => [g.dataset.cluster, g.getAttribute('aria-label'),"
                         " g.querySelector('.gv-bubble-n').textContent, g.querySelectorAll('.gv-arc').length])")
        mine = next(x for x in bubbles if x[0] == cid)
        self.assertIn("Cluster apps/game/data: ", mine[1])
        self.assertTrue(mine[1].endswith("collapsed. Press E to expand"), mine[1])
        self.assertEqual(mine[2], str(self.data["size"]))
        self.assertGreaterEqual(mine[3], 1)                                    # the ring of arcs
        self.assertIn("drawn as bubbles", b.eval("document.querySelector('#graph .gv-bub-note').textContent"))

        self.step("E expands one in place")
        b.eval(f"document.querySelector('#graph .gv-n.gv-bub[data-cluster=\"{cid}\"]').focus()")
        b.key("e", 69)
        b.wait(f"!document.querySelector('#graph .gv-n.gv-bub[data-cluster=\"{cid}\"]')"
               f" && !!document.querySelector('#graph .gv-n:not(.gv-bub)[data-cluster=\"{cid}\"]')", "the cluster open")
        self.assertIn(f"expand={cid}", b.eval("decodeURIComponent(location.hash)"))

        self.step("a bubble opens its panel; Expand all and Collapse all")
        b.click("#graph .gv-n.gv-bub", what="a bubble")
        b.wait("!!document.querySelector('.gv-cluster [data-control=graph_expand]')", "the cluster's panel with Expand")
        b.click(".gv-cluster [data-control=graph_expand]", text="Expand all", what="Expand all")
        b.wait(BUBBLES + ".length === 0", "every cluster open")
        self.assertIn("collapse=none", b.eval("location.hash"))
        b.click(".gv-cluster [data-control=graph_expand]", text="Collapse all", what="Collapse all")
        b.wait(BUBBLES + ".length > 1", "the bubbles again")

        self.step("a node's clusters, and a chip opens one")
        self.open(f"#/p/{pid}/graph?q=ford.cross")
        self.map_mode()
        b.click('#graph .gv-n[data-id="rule:ford.cross"] .gv-mark', what="the ford rule")
        b.wait("[...document.querySelectorAll('.gv-details .gv-in [data-control=graph_cluster]')].length >= 3",
               "the In clusters chips")
        chips = b.eval("[...document.querySelectorAll('.gv-details .gv-in button')].map((x) => x.textContent)")
        self.assertIn("Area: apps/game/data", chips)
        b.click(".gv-details .gv-in button", text="Kind: Where it lives in the project", what="the kind chip")
        b.wait("document.querySelector('#graph .gv-group').value === 'kind'"
               " && (document.querySelector('#gv-c-h') || {}).textContent === 'Where it lives in the project'",
               "the map by kind with the cluster's panel")

        self.step("a node dragged is pinned; the view is saved with its cluster")
        self.open(f"#/p/{pid}/graph?cluster=area")
        self.map_mode()
        self.drag('#graph .gv-n[data-id="rule:ford.cross"] .gv-mark', 60, 40)
        time.sleep(0.3)
        if not b.eval(f"!!document.querySelector('{PINNED} .gv-pin')"):
            self.drag('#graph .gv-n[data-id="rule:ford.cross"] .gv-mark', 60, 40)
        b.wait(f"!!document.querySelector('{PINNED} .gv-pin')", "the pinned node")
        placed = b.eval(f"document.querySelector('{FORD}').getAttribute('transform')")
        b.click("#graph .gc-strip tbody tr button.linkish", text="apps/game/data", what="the data area's row")
        b.wait("(document.querySelector('#gv-c-h') || {}).textContent === 'apps/game/data'", "the cluster's panel")
        b.click('#graph [data-control="graph_presets"]', what="Saved views")
        b.click("#menu-pop .menu-item", text="Save this view…", what="Save this view")
        b.type('#modal input[aria-label="Name of the view"]', "Ford laws in place")
        told = b.eval("document.querySelector('#modal .gv-save').textContent")
        self.assertIn("the cluster open, 1 pinned nodes", told)
        b.click("#modal button.primary", text="Save view", what="Save view")
        b.wait("(document.querySelector('#status .toast') || {}).textContent.includes('Saved')", "the saved toast")

        self.step("opened again, the view restores the cluster and the pin")
        self.open(f"#/p/{pid}/graph")
        self.map_mode()
        b.click('#graph [data-control="graph_presets"]', what="Saved views")
        b.click("#menu-pop .menu-item", text="Ford laws in place", what="the saved view")
        b.wait("(document.querySelector('#gv-c-h') || {}).textContent === 'apps/game/data'", "the panel again")
        self.assertEqual(b.eval(f"document.querySelector('{FORD}').getAttribute('transform')"), placed)
        self.assertTrue(b.eval(f"!!document.querySelector('{PINNED}')"))
        b.click('#graph [data-control="graph_presets"]', what="Saved views")
        b.wait("[...document.querySelectorAll('#menu-pop .menu-item')]"
               ".some((x) => x.textContent.includes('Unpin all (1)'))", "Unpin all in the menu")
        b.key("Escape", 27)

        for mode in ("light", "dark"):
            for px in (1440, 390):
                self.step(f"{mode} {px}")
                self.width(1440)
                self.theme(mode)
                self.width(px)
                self.open(f"#/p/{pid}/graph?cluster=area&collapse=all")
                self.map_mode()
                self.assertTrue(b.eval(FITS), f"scrolls sideways ({mode} {px})")
                self.assertEqual(b.eval(NAMED), [], f"a control without a name ({mode} {px})")
                self.assertGreater(b.eval(BUBBLES + ".length"), 1)
        self.width(1440)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
