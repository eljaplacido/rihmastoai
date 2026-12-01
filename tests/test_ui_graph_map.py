"""The Knowledge graph's organic map in a real browser (FR-GRV2, the owner's FB-0019): headless Chrome over the
DevTools protocol, on a home of two projects (tests/graph_map_fixture.py): a game-shaped one whose code, own rules,
findings and assessment were read, and one with only its starter records.

A product owner opens each project's map and sees it populated: clusters by area with their names, sizes and how
much is tested, and the coverage strip below. What is missing is said in words with its fix; the fix is confirmed
and applied, signed, and its change reaches the project's Inbox. A strip row focuses the map on its cluster and
opens its panel; a node opens its depth (all its links, its history, its source file) and its record. A cluster is
named as a group, and the map then groups by it. The page across projects shows each project's depth with its
set-up. No console error, failed request or Content-Security-Policy violation at any step; nothing scrolls sideways.

It reuses the browser driver of tests/test_ui_drive.py and is skipped when Chrome is missing.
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

from graph_map_fixture import rich, stub  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"


class GraphMapUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-graph-map-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        case = SimpleNamespace(new=lambda mode="mixed", title="Equipment loans": cls.factory.new_project(
            title, mode=mode, maturity="demo"))
        cls.game = rich(case)
        cls.stub = stub(case)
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
        self.browser = Browser(self.chrome, self.tmp / "chrome-map")
        self.addCleanup(self.browser.close)

    def step(self, name: str) -> None:
        b = self.browser
        if b.step != "start":
            b.eval("1")
            time.sleep(0.3)
            self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
            self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
            self.assertTrue(b.eval(FITS), f"scrolls sideways during '{b.step}'")
        b.step = name

    def sign_in(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-product_owner"]', what="the product owner persona")
        b.click("#pp-done", what="Done")

    def open(self, route: str, scope: str = "project") -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!document.querySelector('#graph') && !!document.querySelector('#grid')", "Home")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        b.wait(f"!!document.querySelector('#graph[data-scope={scope}][data-drawn] .gv-map .gv-n')", f"the map at {route}")

    def toast(self, words: str) -> str:
        return self.browser.wait(f"(() => {{ const t = [...document.querySelectorAll('#status .toast')].map((x) => x.textContent)"
                                 f".join(' '); return t.includes({words!r}) && t; }})()", f"the toast '{words}'")

    def test_FR_GRV2_AC_7_a_product_owner_explores_fixes_and_formalizes_on_the_map(self):
        b, pid = self.browser, self.game.pid
        self.step("sign in")
        self.sign_in()

        self.step("the map is populated by area")
        self.open(f"#/p/{pid}/graph")
        hulls = b.eval("[...document.querySelectorAll('#graph .gv-hl-t')].map((x) => x.textContent)")
        self.assertTrue(any(h.startswith("apps/game/data · ") and "2/3 tested" in h for h in hulls), hulls)
        self.assertTrue(any(h.startswith("apps/game/scripts") for h in hulls), hulls)
        kinds = set(b.eval("[...document.querySelectorAll('#graph .gv-n')].map((g) => g.dataset.kind)"))
        self.assertTrue({"requirement", "native_rule", "area", "assessment_check", "gap"} <= kinds, kinds)
        first = b.eval("document.querySelector('#graph .gc-strip tbody tr').dataset.cluster")
        self.assertEqual(first, b.eval("document.querySelector('#graph .gv-hl-t') && [...document.querySelectorAll('#graph .gv-hl')]"
                                       ".find((g) => g.textContent.startsWith('apps/game/scripts')).dataset.cluster"))

        self.step("what is missing says so, with its fix")
        missing = b.eval("document.querySelector('#graph .gv-missing').textContent")
        self.assertIn("changed in the last 30 days with nothing traced (apps/game/scripts)", missing)

        self.step("a strip row opens its cluster")
        b.click("#graph .gc-strip tbody tr button.linkish", text="apps/game/scripts", what="the busy area's row")
        b.wait("(document.querySelector('#gv-c-h') || {}).textContent === 'apps/game/scripts'", "the cluster's panel")
        self.assertIn("together because they live in the apps/game/scripts area",
                      b.eval("document.querySelector('.gv-cluster').textContent"))
        self.assertTrue(b.eval("document.querySelector('#graph .gv-hull.on') !== null"))

        self.step("the fix is confirmed and applied")
        b.click("#graph .gv-missing button[data-control=graph_fix]", what="Capture what the busy areas need")
        b.wait("!!document.querySelector('#modal .gf-confirm')", "the fix shown before it runs")
        self.assertIn("file change", b.eval("document.querySelector('#modal .gf-confirm').textContent"))
        b.click("#modal button.primary", text="Confirm", what="Confirm")
        self.toast("1 applied")
        applied = self.game.ledger().of_kind("fix_applied")
        self.assertEqual([r["event"]["payload"]["fix"] for r in applied], ["graph.active_uncaptured"])
        self.assertTrue(list(self.game.path("canon", "inbox").glob("C-*.json")))     # the change is in the Inbox

        self.step("a node opens in depth, with its record")
        self.open(f"#/p/{pid}/graph?q=ford.cross")
        b.click('#graph .gv-n[data-id="rule:ford.cross"] .gv-mark', what="the ford rule")
        b.wait("!!document.querySelector('.gv-depth h4') && document.querySelector('.gv-details').textContent.includes('All its links (2)')",
               "the rule's depth")
        text = b.eval("document.querySelector('.gv-details').textContent")
        self.assertIn("apps/game/data/laws/ford.json:3", text)
        self.assertIn("ford_test.gd", text)
        self.assertTrue(b.eval("!!document.querySelector('.gv-details a.btn[href]')"))        # Open the record

        self.step("a cluster is named as a group")
        self.open(f"#/p/{pid}/graph")
        data = b.eval("[...document.querySelectorAll('#graph .gc-strip tbody tr')].find((r) => r.textContent.startsWith('apps/game/data')).dataset.cluster")
        b.click(f'#graph .gc-strip tr[data-cluster="{data}"] button.linkish', what="the data area's row")
        b.wait("(document.querySelector('#gv-c-h') || {}).textContent === 'apps/game/data'", "its panel")
        b.click(".gv-cluster button[data-control=graph_formalize]", what="Name this group")
        b.wait("!!document.querySelector('#modal .gf-form input')", "the name dialog")
        b.eval("document.querySelector('#modal .gf-form input').value = ''")
        b.type("#modal .gf-form input", "Ford laws")
        b.click("#modal button.primary", text="Name the group", what="Name the group")
        self.toast("Named “Ford laws”")
        b.wait("location.hash.includes('cluster=group') && [...document.querySelectorAll('#graph .gv-hl-t')].some((x) => x.textContent.startsWith('Ford laws'))",
               "the map grouped by the named group")
        self.assertEqual(self.game.ledger().of_kind("group_named")[-1]["event"]["payload"]["person"], PERSON)

        self.step("the starter-only project says what is missing")
        self.open(f"#/p/{self.stub.pid}/graph")
        self.assertIn("starter records", b.eval("document.querySelector('#graph .gv-missing').textContent"))
        self.assertTrue(b.eval("!!document.querySelector('#graph .gv-missing button[data-control=graph_fix]')"))

        self.step("every project's depth across projects")
        self.open("#/graph", scope="factory")
        rows = b.eval("[...document.querySelectorAll('#graph .gc-depth tbody tr')].map((r) => r.textContent)")
        self.assertTrue(any(r.startswith("Stock levels service") and "Only the starter records" in r for r in rows), rows)
        self.assertTrue(any(r.startswith("Trail game") for r in rows), rows)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
