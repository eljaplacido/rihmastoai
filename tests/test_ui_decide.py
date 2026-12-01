"""Decide what matters, the Inbox's strip and batches on Jobs in a real browser (FR-DEC1-AC-7; FB-0014).

A fixture home holds a project with something of every kind waiting (a change, a stuck task, two agent actions, an
ask), a project with nothing waiting and a project adopted from a small repository never read for alignment. A
product owner opens Decide what matters: every project has its row, the numbers filter the chart, a row opens its
record in the drill drawer, the adopted project says what cannot be known and Read it now reads it on one
confirmation; Settle applies Rihma's proposals in one signed batch, and Jobs shows that batch item by item with the
earlier one recorded. The Inbox carries the same chart, compact. Checked at 1440 and 390 pixels: nothing scrolls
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

from data_fixture import adopted  # noqa: E402
from decide_fakes import waiting  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import action_gate  # noqa: E402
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
          " ? d.innerText : ''; })()")


class DecideUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-decide-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.clock = FixedClock()
        cls.factory = Factory(cls.tmp / "home", clock=cls.clock)
        cls.p = cls.factory.new_project("Equipment loans", mode="assume", maturity="demo")
        cls.ids = waiting(cls.p)
        cls.quiet = cls.factory.new_project("Room bookings", mode="assume", maturity="demo")
        cls.adopted = adopted(cls)
        cls.clock.advance(hours=7)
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
        self.browser = Browser(self.chrome, self.tmp / "chrome-decide")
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
            b.screenshot(self.shots / f"decide-{where.replace(' ', '-')}.png")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})
        time.sleep(0.3)

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.eval(f"location.hash = '{route}'")
        self.browser.wait(ready, what, timeout=40)

    def toast(self, pattern: str, what: str) -> None:
        self.browser.wait("(() => { const t = document.querySelector('#status'); return !!t && "
                          f"/{pattern}/i.test(t.textContent); }})()", what, timeout=40)

    def test_FR_DEC1_AC_7_every_project_has_its_row_a_row_drills_a_missing_read_is_fixed_and_a_batch_settles(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-product_owner"]', what="the product owner persona")
        b.click("#pp-done", what="Done")

        # populated per project: the chart's rows and each project's row of the scorecard
        self.go("#/decide", "document.querySelectorAll('.dq-row').length >= 5 && document.querySelectorAll('.nvs-row').length >= 3",
                "the chart and the projects' rows")
        rows = b.eval("Array.from(document.querySelectorAll('.nvs-row')).map((x) => x.textContent)")
        self.assertTrue({"Equipment loans", "Room bookings", self.adopted.meta["title"]} <= set(rows), rows)
        self.assertIn("block", b.eval("document.querySelector('.dq-said').textContent"))
        self.check("the decide page 1440")

        # a number filters the chart: holding work up shows the stuck task and the agents waiting to act, only
        b.click('[data-key="dq-tile:blocking"]', what="Holding work up")
        b.wait("document.querySelectorAll('.dq-row').length === "
               "Number(document.querySelector('[data-key=\"dq-tile:blocking\"] .dq-n').textContent) && "
               "Array.from(document.querySelectorAll('.dq-row')).every((x) => x.classList.contains('is-blocking'))",
               "the blocking rows alone")
        self.assertIn(self.ids["escalation"], b.eval("document.querySelector('.dq-chart').textContent"))
        b.click('[data-key="dq-tile:blocking"]', what="Holding work up again, for every row")

        # a row drills to its record: the file it is kept in, its trail, Rihma's proposal
        key = f"{self.p.pid}|{self.ids['change']}"
        b.click(f'[data-key="dq-row:{key}"] .dq-open', what="the change's row")
        text = b.wait(DRAWER, "the change's drawer")
        self.assertIn(f"canon/inbox/{self.ids['change']}.json", text)
        self.assertIn("Rihma proposes", text)
        self.assertIn("you would sign as Product owner", text)      # the persona the batch signs it with
        self.check("the change's drawer")
        b.eval("document.querySelector('#td-drawer').close()")

        # missing data says so and how to fix it; Read it now reads the repository on one confirmation
        missing = b.eval("document.querySelector('.dq-missing').textContent")
        self.assertIn("never read for alignment", missing)
        b.click('[data-key="dq-fix:decide.align_scan"]', what="Read it now")
        b.click('[data-key="fx-confirm"]', what="Apply in the confirmation")
        b.wait("!document.querySelector('.dq-missing') && document.querySelectorAll('[data-source=\"repo\"]').length >= 1",
               "the repository read and its proposals in the chart", timeout=60)
        self.assertTrue(self.adopted.path("alignment/scan.json").exists())

        # Rihma's proposals settled in one signed batch, the stuck task left with the person
        b.wait("!!document.querySelector('[data-key=\"dq-settle\"]:not([disabled])')", "Settle")
        b.eval("document.querySelectorAll('[data-key^=\"dq-pick:\"]').forEach((x) => { if (!x.dataset.key.includes('"
               + self.p.pid + "')) x.click(); })")       # only this project's, so the repository stays to decide
        b.click('[data-key="dq-settle"]', what="Settle")
        b.click('[data-key="dq-confirm"]', what="Settle in the confirmation")
        b.wait("!!document.querySelector('.dq-result')", "the batch's result")
        time.sleep(2)                                                  # no last poll of the live card paints over it
        self.assertTrue(b.eval("!!document.querySelector('.dq-result')"), "the result was painted over")
        self.assertIn(self.ids["change"], b.eval("document.querySelector('.dq-result').textContent"))
        self.assertEqual(Canon(self.p).get_card(self.ids["change"])["state"], "decided")
        self.assertEqual(action_gate.get(self.p, self.ids["low"])["decision"]["person"], PERSON)
        self.assertEqual(Canon(self.p).get_card(self.ids["escalation"])["state"], "open")
        b.click('[data-key="dq-close"]', what="Close")

        # Jobs: the batch item by item, each with what it did and its link, and the earlier batch recorded
        self.go("#/jobs", "!!document.querySelector('.bt-card[data-kind=\"decide\"] .bt-item')", "the batch on Jobs")
        items = b.eval("Array.from(document.querySelectorAll('.bt-card[data-kind=\"decide\"] .bt-item')).map((x) => x.dataset.state)")
        self.assertTrue(items and set(items) == {"done"}, items)
        self.assertIn("deferred", b.eval("document.querySelector('.bt-card[data-kind=\"decide\"]').textContent"))
        self.assertTrue(b.eval("!!document.querySelector('.bt-past [data-control=\"record_trail\"]')"))
        b.click(".bt-past [data-control=\"record_trail\"]", what="the earlier batch's record")
        self.assertIn("ledger.jsonl", b.wait(DRAWER, "the batch's record"))
        b.eval("document.querySelector('#td-drawer').close()")
        self.check("jobs 1440")

        # the Inbox carries the same chart, compact, and it holds at phone width
        self.width(390)
        self.go("#/inbox", "!!document.querySelector('.dq-compact .dq-row')", "the Inbox's strip")
        self.check("the inbox 390")
        self.go(f"#/p/{self.p.pid}/triage", "!!document.querySelector('.dq-row') && !!document.querySelector('#nvl-g-h')",
                "the project's Decide what matters")
        self.check("the project's decide 390")


if __name__ == "__main__":
    unittest.main()
