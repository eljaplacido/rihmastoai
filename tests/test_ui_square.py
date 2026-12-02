"""The Square's signals in a real browser (FR-SIG1-AC-9; FB-0015, FB-0014).

A fixture home holds a small game adopted from a repository where its players already talk (tests/signal_fixture.py)
and a web service built here with nothing found yet. A product owner opens the Square: every project has a row of
where its users are heard; the game's testers are found and not collected, and its cell's drawer collects them with
one signed click, after which the cell is ok and the signals, themes, weekly volume and flow are drawn; a signal opens
its drill drawer with the file it is kept in and the loop from report to running; the web service's missing families
say how to start listening; Try it shows what to test in this build. Checked at 1440 and 390 pixels: nothing scrolls
sideways, every control has a name, no console error, failed request or CSP violation.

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

import signal_fixture  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import signal_detect, signal_found  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main summary,"
         " #td-drawer[open] button, #td-drawer[open] a[href]').forEach((el) => {"
         " if (!el.getClientRects().length) return;"
         " const name = el.getAttribute('aria-label') || el.textContent.trim() || el.title;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading the records')"
          " ? d.innerText : ''; })()")


class SquareUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-square-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-11-23T12:00:00Z"))
        signal_detect.clear()
        signal_found.forget()
        cls.game = signal_fixture.adopted(cls)
        cls.web = cls.factory.new_project("Booking site", mode="assume", maturity="demo", profile="web_service")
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
            b.screenshot(self.shots / f"square-{where.replace(' ', '-')}.png")

    def cell(self, title: str, column: str) -> str:
        return (f"Array.from(document.querySelectorAll('.sqs-cov .nvs-cell')).find((x) => (x.getAttribute('aria-label')"
                f" || '').startsWith('{title} · {column}:'))")

    def square(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square"})
        b.wait("document.querySelectorAll('.sqs-cov .nvs-row').length === 2 && !!document.querySelector('.sqs-tells')",
               "the Square's signals", 60)

    def test_FR_SIG1_AC_9_every_project_listed_a_cell_collects_a_signal_drills_and_a_gap_says_how(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-product_owner"]', what="the product owner persona")
        b.click("#pp-done", what="Done")

        # populated per project: each has a row; the game's testers are found, Rihma suggests collecting them
        self.square()
        rows = b.eval("Array.from(document.querySelectorAll('.sqs-cov .nvs-row')).map((x) => x.textContent)")
        self.assertEqual(sorted(rows), ["Booking site", "Lakeside Village"])
        self.assertIn("What this tells you", b.eval("document.querySelector('.sqs-tells').innerText"))
        b.wait("!!document.querySelector('.fx-panel:not([hidden])') && "
               "document.querySelector('.fx-panel').innerText.includes('Collect the reports testers')", "Rihma suggests")
        self.assertEqual(b.eval(self.cell("Lakeside Village", "Testers and playtests") + ".dataset.state"), "suggested")
        self.check("the square 1440")

        # the found cell's drawer collects it on one signed click; the cell is ok after
        b.eval(self.cell("Lakeside Village", "Testers and playtests") + ".click()")
        text = b.wait(DRAWER, "the testers' drawer")
        self.assertIn("docs/evidence/reports.jsonl", text)
        self.assertIn("3 reports people found", text)
        b.click('[data-key="sq-collect:file:docs/evidence/reports.jsonl"]', what="Collect it")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /collected/.test(t.textContent); })()",
               "the toast of the collection")
        b.wait(self.cell("Lakeside Village", "Testers and playtests") + ".dataset.state === 'ok'", "the cell ok now", 60)
        b.wait("document.querySelectorAll('.sqs-sig').length === 3 && !!document.querySelector('.sqs-theme') && "
               "!!document.querySelector('#sq-volume-h').closest('.card').querySelector('.col.mark')", "signals, themes and weekly volume")
        self.assertIn("Arrived", b.eval("document.querySelector('.sqs-flow').innerText"))

        # a signal drills to its record: the file it is kept in and the loop from report to running
        b.click('[data-key="sq-sig:SS-1:r1.boat-sinks"]', what="the sinking boat")
        text = b.wait(DRAWER, "the signal's drawer")
        self.assertIn("docs/evidence/reports.jsonl", text)
        self.assertIn("Fixed in the code", text)
        self.assertIn("the boat floats", text)
        self.check("the signal's drawer")
        b.eval("document.querySelector('#td-drawer').close()")
        time.sleep(0.3)   # the drawer empties itself on its close event, which comes a moment later

        # Rihma suggests applies a fix and the Square shows what it collected at once, with no reload (review 2026-12-01)
        b.click('[data-key="fx-apply:signals.collect.playtest_notes"]', what="Apply the playtest notes")
        b.click('[data-key="fx-confirm"]', what="Apply")
        b.wait("document.querySelectorAll('.sqs-sig').length === 5", "the playtest notes among the signals", 60)

        # stopped, a source says so and offers to collect it again
        b.eval(self.cell("Lakeside Village", "Testers and playtests") + ".click()")
        b.wait(DRAWER, "the testers' drawer")
        b.click('[data-key="sq-stop:SS-1"]', what="Stop")
        b.wait(self.cell("Lakeside Village", "Testers and playtests") + ".dataset.state === 'ok'", "the notes still heard", 60)
        time.sleep(0.3)
        b.eval(self.cell("Lakeside Village", "Testers and playtests") + ".click()")
        b.wait(DRAWER, "the testers' drawer again")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"sq-collect:file:docs/evidence/reports.jsonl\"]').textContent.trim()"),
                         "Collect again")
        b.click('[data-key="sq-collect:file:docs/evidence/reports.jsonl"]', what="Collect again")
        b.wait("document.querySelectorAll('.sqs-sig').length === 5 && !document.querySelector('#td-drawer[open]')", "collected again", 60)

        # a missing family says so and how to start listening, with a page to do it and Ask Rihma
        b.eval(self.cell("Booking site", "People using it") + ".click()")
        text = b.wait(DRAWER, "the web service's people drawer")
        self.assertIn("Nothing found here yet", text)
        self.assertIn("feedback chat", text)
        self.assertTrue(b.eval(f"!!document.querySelector('#td-drawer[open] [data-key=\"sq-gap-ask:{self.web.pid}:people\"]')"))
        b.eval("document.querySelector('#td-drawer').close()")
        time.sleep(0.3)   # the drawer empties itself on its close event, which comes a moment later
        self.assertIn("Booking site", b.eval("document.querySelector('#sq-gaps-h').closest('.card').innerText"))
        self.assertTrue(b.eval(f"!!document.querySelector('.sqs-gaps [data-key=\"sq-gap:{self.web.pid}:people\"]')"))

        # a phone: nothing sideways
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1, "mobile": True})
        time.sleep(0.4)
        self.square()
        self.check("the square 390")
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})

        # Try it: what to test in this build, what is known
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.game.pid}/try"})
        b.wait("!!document.querySelector('#tb-test-h') && !!document.querySelector('.tb-item')", "Try it per build")
        self.assertIn("The boat sinks", b.eval("document.querySelector('#tb-test-h').closest('.card').innerText"))
        self.assertIn("The map is too dark", b.eval("document.querySelector('#tb-known-h').closest('.card').innerText"))
        self.check("try it per build")


if __name__ == "__main__":
    unittest.main()
