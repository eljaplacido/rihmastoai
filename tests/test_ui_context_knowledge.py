"""What each agent knows, how fresh, how deep, across projects, in a real browser (FR-CTX2-AC-5, FR-DAT1-AC-9).

A fixture home holds a project adopted from a small repository whose own plans are read (two requirements) but
given to no agent, with a folder map that cut a file, and a project built here. A developer opens the project's
Context view through a ?reach=own_plans link: the reach grid is drawn, the own-plans row is highlighted, a held cell
has a name in words and opens its drawer with where it is held and Ask Rihma how to give it. The freshness lanes
are drawn: a read opens its ledger record, a lane's chip opens the source's drawer. The reading depth's segment
opens its file list. On Data and context the coverage grid comes first; a cell goes to the project's reach row and
the sort switches. Each card's lede has what it tells and why it matters, and the why changes with the persona. At
390 pixels the grid and the lanes read as lists. Every step: nothing scrolls sideways, every control has a name, no
console error, failed request or CSP violation. While the packs are built again (right after a restart, or kept
packs past their fresh time) the Context view says when the sizes were measured and still draws every card.

Written for the integrator; skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser).
"""

import contextlib
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import context_packs  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main summary,"
         " #td-drawer[open] button, #td-drawer[open] a[href]').forEach((el) => {"
         " if (!el.getClientRects().length) return;"
         " const name = el.getAttribute('aria-label') || el.textContent.trim() || el.title;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !/Reading/.test(d.innerText)"
          " ? d.innerText : ''; })()")
NATIVE = {"at": "2026-11-20T00:00:00Z", "requirements": [{"id": "R-1"}, {"id": "R-2"}], "findings": [], "tasks": [],
          "results": []}
FILES = [{"path": "README.md", "size": 900, "kind": "doc", "action": "read", "why": "read in full", "chars": 900,
          "of": 900},
         {"path": "AGENTS.md", "size": 7000, "kind": "doc", "action": "summarised",
          "why": "the budget: its first 4,970 of 7,000 characters", "chars": 4970, "of": 7000}] + [
    {"path": f"src/m{i}.py", "size": 10, "kind": "code", "action": "listed", "why": "code: listed", "chars": 0}
    for i in range(12)]


class ContextKnowledgeUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ctx-knowledge-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.p = adopted(cls)
        cls.p.write("native_read.json", NATIVE)
        cls.p.write("material.json", {"files": FILES, "not_looked_at": 0, "budget": 40000, "cut": ["AGENTS.md"],
                                      "totals": {"files": len(FILES), "read": 1, "summarised": 1, "listed": 12,
                                                 "skipped": 0, "secrets": 0, "chars": 5870, "budget": 40000}})
        cls.built = cls.factory.new_project("Built here", mode="assume", maturity="demo")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        if cls.lanes_env is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes_env
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-ctx-knowledge")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def check(self, where: str) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during {where}")
        self.assertEqual(b.violations(), [], f"CSP violations during {where}")
        self.assertTrue(b.eval(FITS), f"{where} scrolls sideways")
        self.assertEqual(b.eval(NAMED), [], f"{where}: a control without a name")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"ctx-knowledge-{where.replace(' ', '-')}.png")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})
        time.sleep(0.3)

    def persona(self, pid: str) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        if not b.eval("document.querySelector('#person').value"):
            b.type("#person", PERSON)
        b.click(f'label[for="pp-{pid}"]', what=f"the {pid} persona")
        b.click("#pp-done", what="Done")

    def close_drawer(self) -> None:
        self.browser.eval("document.querySelector('#td-drawer').close()")

    def whys(self) -> str:
        return self.browser.eval("Array.from(document.querySelectorAll('#main .dv-why')).map((x) => x.textContent)"
                                 ".join(' | ')")

    def test_FR_CTX2_AC_5_reach_lanes_depth_and_coverage_drill_and_say_why_per_persona(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        self.persona("developer")

        # the reach grid, its own-plans row highlighted by the link, a held cell named in words and drilled
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.p.pid}/context?reach=own_plans"})
        b.wait("!!document.querySelector('.kr-grid .kr-row.kr-hl[data-reach=\"own_plans\"]')", "the reach row")
        label = b.eval("document.querySelector('.kr-row[data-reach=\"own_plans\"] .kr-cell.s-held')"
                       ".getAttribute('aria-label')")
        self.assertIn("held but not given", label)
        b.eval("document.querySelector('.kr-row[data-reach=\"own_plans\"] .kr-cell.s-held').click()")
        text = b.wait(DRAWER, "the held cell's drawer")
        self.assertIn("native_read.json", text)
        self.assertIn("Ask Rihma how to give it", text)
        self.check("the reach drawer")
        self.close_drawer()

        # every card on the Context view has what it tells and why it matters for a developer
        b.wait("document.querySelectorAll('#main .dv-why').length >= 6", "the why lines")
        self.assertIn("For you as Developer", self.whys())
        dev = self.whys()

        # the lanes: a read opens its ledger record, a lane's chip opens the source with its Re-read
        b.wait("!!document.querySelector('#cx-lanes-h') && !!document.querySelector('.cl-chart [data-mark^=\"L-\"]')",
               "the freshness lanes")
        b.eval("document.querySelector('.cl-chart [data-mark^=\"L-\"]').click()")
        self.assertIn("ledger.jsonl", b.wait(DRAWER, "a read's ledger record"))
        self.close_drawer()
        b.wait("!document.querySelector('#td-drawer[open]')", "drawer closed")
        b.click('.cl-chart .cl-chip[data-source="structure"]', what="the structure chip")
        self.assertIn("alignment/scan.json", b.wait(DRAWER, "the structure source's drawer"))
        self.close_drawer()

        # the reading depth: a segment opens its files
        b.wait("!!document.querySelector('[data-key=\"cd-seg:listed\"]')", "the reading depth")
        b.click('[data-key="cd-seg:listed"]', what="the listed segment")
        self.assertIn("src/m0.py", b.wait(DRAWER, "the listed files"))
        self.check("the depth drawer")
        self.close_drawer()

        # the persona switched: the why lines change
        self.persona("it")
        b.wait("document.querySelectorAll('#main .dv-why').length >= 6 && "
               "Array.from(document.querySelectorAll('#main .dv-why')).some((x) => x.textContent.includes('IT'))",
               "the why lines for IT")
        self.assertNotEqual(self.whys(), dev)

        # Data and context: the coverage grid first, a cell to the project's reach row, the sort switches
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/data"})
        b.wait("!!document.querySelector('#main .card #data-coverage-h') && "
               "!!document.querySelector('[data-control=\"data_coverage\"] .nvs-cell[data-state=\"gap\"]')",
               "the coverage grid")
        first = b.eval("document.querySelector('#main .card .card-t').id")
        self.assertEqual(first, "data-coverage-h")
        self.assertTrue(b.eval("document.querySelectorAll('#main .dv-tells').length >= 5"))
        b.click('[data-key="coverage-sort:name"]', what="sort by name")
        b.wait("document.querySelector('[data-key=\"coverage-sort:name\"]').getAttribute('aria-checked') === 'true'",
               "the name sort")
        self.check("the data page 1440")
        b.eval("document.querySelector('[data-control=\"data_coverage\"] .nvs-cell[data-state=\"gap\"][aria-label*=\"Own plans\"]').click()")
        b.wait(f"location.hash.startsWith('#/p/{self.p.pid}/context?reach=') && !!document.querySelector('.kr-hl')",
               "the project's reach row")

        # a phone: the grid and the lanes as lists, nothing sideways
        self.width(390)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.p.pid}/context?reach=own_plans"})
        b.wait("!!document.querySelector('.kr-list .kr-li.kr-hl') && !!document.querySelector('.cl-text .cl-tr')",
               "the phone lists")
        self.assertFalse(b.eval("!!document.querySelector('.kr-wrap').getClientRects().length"))
        self.check("the context view 390")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/data"})
        b.wait("!!document.querySelector('[data-control=\"data_coverage\"] .nvs-grid')", "the coverage grid at 390")
        self.check("the data page 390")

    def test_FR_CTX2_AC_5_context_while_its_packs_are_built_again_draws_every_card_without_an_error(self):
        real = context_packs.rows

        def refreshing(factory, project, *, persona=None):
            got, measured_at, _ = real(factory, project, persona=persona)
            return got, measured_at or "2026-11-20T08:00:00Z", True

        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        self.persona("developer")
        with mock.patch.object(context_packs, "rows", refreshing):
            b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.p.pid}/context"})
            note = b.wait("(() => { const n = Array.from(document.querySelectorAll('.cx-pack-list [role=\"status\"]'))"
                          ".find((x) => /building them again now/.test(x.textContent));"
                          " return n ? n.textContent : ''; })()",
                          "the note that the packs are built again")
            self.assertIn("Sizes as measured ", note)
            self.assertNotIn("not defined", b.eval("document.querySelector('.cx-body').innerText"))
            b.wait("!!document.querySelector('.kr-grid') && !!document.querySelector('#cx-packs-h')",
                   "the reach grid and the packs beside the note")
            self.check("the context view while its packs are built again")


if __name__ == "__main__":
    unittest.main()
