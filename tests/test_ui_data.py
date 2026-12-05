"""The Data and context page and a project's Context view in a real browser (FR-DAT1-AC-6; FB-0018, FB-0014).

A fixture home holds a project adopted from a small repository (its code never read for its structure yet) and a
project built here. A person opens Data and context: every project has a row, each card starts with what it tells
and what to do, and a cell opens the drill drawer with the source's file, who read it and the fix. The missing
structure says it was never read and what Rihma suggests; pressing "Read its code's structure again", signed, reads
it, and the cell is ok after. A store opens its largest entries, a project's record of events its latest records.
On the project's Context view a count opens the records behind it and a record its trail. Checked at 1440 and 390
pixels: nothing scrolls sideways, every control has a name, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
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

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main summary,"
         " #td-drawer[open] button, #td-drawer[open] a[href]').forEach((el) => {"
         " if (!el.getClientRects().length) return;"
         " const name = el.getAttribute('aria-label') || el.textContent.trim() || el.title;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading the records')"
          " && !d.innerText.includes('Reading the source') ? d.innerText : ''; })()")


class DataUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-data-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.p = adopted(cls)
        cls.card = Canon(cls.p).card("change", "Add a return date")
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
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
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
            b.screenshot(self.shots / f"data-{where.replace(' ', '-')}.png")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})
        time.sleep(0.3)

    def cell(self, title: str, column: str) -> str:
        return (f"Array.from(document.querySelectorAll('.nvs-cell')).find((x) => (x.getAttribute('aria-label') || '')"
                f".startsWith('{title} · {column}:'))")

    def drawer(self, what: str) -> str:
        return self.browser.wait(DRAWER, what)

    def close_drawer(self) -> None:
        self.browser.eval("document.querySelector('#td-drawer').close()")

    def data_page(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/data"})
        b.wait("document.querySelectorAll('[data-control=\"data_sources\"] .nvs-row').length === 2"
               " && !!document.querySelector('.dv-ledgers .dv-row')",
               "the sources grid and the ledgers")

    def test_FR_DAT1_AC_6_every_project_has_a_row_each_cell_drills_to_its_record_and_a_fix_is_applied(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        # populated per project, each card saying what it tells
        self.data_page()
        rows = b.eval("Array.from(document.querySelectorAll('[data-control=\"data_sources\"] .nvs-row'))"
                      ".map((x) => x.textContent)")
        self.assertEqual(sorted(rows), ["Built here", "Loans of the data desk"])
        tells = b.eval("Array.from(document.querySelectorAll('.dv-tells')).map((x) => x.textContent).join(' | ')")
        self.assertIn("2 projects", tells)
        self.assertIn("What this home keeps on disk", tells)
        self.check("the data page 1440")

        # the missing structure: the drawer says it was never read, where it would be kept and what fixes it
        b.eval(self.cell("Loans of the data desk", "What its code holds") + ".click()")
        text = self.drawer("the structure's drawer")
        self.assertIn("never read", text)
        self.assertIn("alignment/scan.json", text)
        self.assertIn("Rihma suggests", text)
        self.check("the missing structure's drawer")
        b.click('[data-key="td:dv-reread:structure"]', what="Read its code's structure again")
        b.wait('!!document.querySelector(\'#modal[open] [data-key="dv-reread-confirm"]\')',
               "the re-read confirmation dialog")
        b.click('#modal[open] [data-key="dv-reread-confirm"]', what="Confirm re-read")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /Done|scan/i.test(t.textContent); })()",
               "the toast of the reading")
        self.assertTrue(self.p.path("alignment", "scan.json").exists())
        self.data_page()
        b.wait(self.cell("Loans of the data desk", "What its code holds") + ".dataset.state === 'ok'", "the cell ok now")

        # a cell that is read: who read it, as a step that opens its ledger record
        b.eval(self.cell("Loans of the data desk", "What its code holds") + ".click()")
        text = self.drawer("the structure's drawer again")
        self.assertIn(PERSON, text)
        b.eval("document.querySelector('#td-drawer .dv-trail .dv-link').click()")
        b.wait("(() => { const d = document.querySelector('#td-drawer[open]'); return d && /ledger record/.test(d.innerText)"
               " && d.innerText.includes('ledger.jsonl'); })()", "the ledger record of the reading")
        self.close_drawer()

        # a store opens its largest entries; a project's record of events its latest records
        b.click('[data-store="projects"]', what="the projects store")
        self.assertIn("Loans of the data desk", self.drawer("the store's drawer"))
        self.close_drawer()
        b.click(f'[data-key="dv-ledger:{self.p.pid}"]', what="the project's record of events")
        self.assertIn("Latest records", self.drawer("the ledger's drawer"))
        self.close_drawer()

        # the project's Context view: a count opens the records behind it, a record its trail
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.p.pid}/context"})
        b.wait("!!document.querySelector('.dv-src .dv-row[data-source=origin]') && "
               "!!document.querySelector('[data-key=\"dv-n:cards:\"]')", "the sources and the counts")
        b.click('[data-key="dv-n:cards:"]', what="the cards count")
        self.assertIn(self.card["id"], self.drawer("the cards list"))
        b.click(f'[data-key="dv-rec:{self.card["id"]}"]', what="the card")
        text = self.drawer("the card's trail")
        self.assertIn("Add a return date", text)
        self.assertIn(f"canon/inbox/{self.card['id']}.json", text)
        self.check("the card's trail")
        self.close_drawer()

        # a phone: the same, nothing sideways
        self.width(390)
        self.data_page()
        self.check("the data page 390")
        b.eval(self.cell("Built here", "Its record of events") + ".click()")
        self.drawer("a built project's record of events")
        self.check("a drawer at 390")


if __name__ == "__main__":
    unittest.main()
