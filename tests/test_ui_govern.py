"""Governance and delivery in a real browser (FR-GOV1-AC-8; FB-0014 for the governance and delivery pages).

A fixture home holds a project adopted from a small repository and a project built here. A person opens Governance
and delivery: both projects have a row, every area a column, and a cell opens the drawer with the area's items, its
mode and its fix. The record of events of the adopted project was never anchored: the Ledger view says so in words
with Rihma's fix, a record of the list opens its file and trail, and "Anchor now", signed, anchors it. On the IT
checks view the checks its type needs are off: the fix button turns them on, signed once, and the row is as it
should be after. Enforce and apply is chosen for an area, signed. The Releases view follows the latest change hop by
hop, the first unknown hop marked, each hop opening its record. Checked at 1440 and 390 pixels: nothing scrolls
sideways, every control has a name, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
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

from data_fixture import adopted  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import govern  # noqa: E402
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
TOAST = "(() => { const t = document.querySelector('#status .toast'); return t ? t.textContent : ''; })()"


class GovernUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-govern-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.p = adopted(cls)
        cls.built = cls.factory.new_project("Built here", mode="assume", maturity="demo")
        govern.clear_cache()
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
        govern.clear_cache()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-govern")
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
            b.screenshot(self.shots / f"govern-{where.replace(' ', '-')}.png")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})
        time.sleep(0.3)

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what, timeout=60)

    def cell(self, title: str, column: str) -> str:
        return (f"Array.from(document.querySelectorAll('.gv-matrix .nvs-cell')).find((x) => (x.getAttribute('aria-label')"
                f" || '').startsWith('{title} · {column}:'))")

    def toast(self, pattern: str, what: str) -> None:
        self.browser.wait(f"new RegExp({pattern!r}).test({TOAST})", what, timeout=40)

    def close_drawer(self) -> None:
        self.browser.eval("document.querySelector('#td-drawer').close()")

    def test_FR_GOV1_AC_8_every_project_has_its_row_a_row_drills_to_its_record_and_a_fix_and_the_mode_work(self):
        b = self.browser
        pid = self.p.pid
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        # every project has a row; every area a column; a cell opens the area's items, mode and fix
        self.go("#/govern", "document.querySelectorAll('.gv-matrix .nvs-row').length === 2", "the governance matrix")
        rows = b.eval("Array.from(document.querySelectorAll('.gv-matrix .nvs-row')).map((x) => x.textContent)")
        self.assertEqual(sorted(rows), ["Built here", "Loans of the data desk"])
        cols = b.eval("Array.from(document.querySelectorAll('.gv-matrix .nvs-col-t')).map((x) => x.textContent)")
        self.assertEqual(len(cols), len(govern.AREAS))
        self.assertEqual(b.eval("document.querySelectorAll('.gv-strip-i').length"), len(govern.AREAS))
        self.check("the governance page 1440")
        b.eval(self.cell("Loans of the data desk", "Ledger and evidence") + ".click()")
        text = b.wait("(() => { const t = " + DRAWER + "; return t.includes('never anchored') ? t : ''; })()",
                      "the ledger cell's drawer")
        self.assertIn("Audit and trace", text)
        self.assertIn("Anchor the record of events", text)       # the missing data says how Rihma fixes it
        self.check("the ledger cell's drawer")
        self.close_drawer()

        # the Ledger view: the missing anchor in words with its fix; a record opens its file and trail; anchor now
        self.go(f"#/p/{pid}/ledger", "!!document.querySelector('[data-panel=\"govern:ledger\"] .gv-items') && "
                "!!document.querySelector('.gv-led-t tbody tr')", "the ledger view's panels")
        panel = b.eval("document.querySelector('[data-area=\"ledger\"]').innerText")
        self.assertIn("never anchored", panel)
        self.assertIn("Anchor the record of events", panel)
        b.eval("document.querySelector('.gv-led-t tbody tr:last-child .dv-link').click()")
        text = b.wait("(() => { const t = " + DRAWER + "; return t.includes('ledger.jsonl') ? t : ''; })()",
                      "a record's drawer")
        self.assertIn("L-0", text)
        self.check("a ledger record's drawer")
        self.close_drawer()
        b.click('[data-key="gv-anchor"]', what="Anchor now")
        self.toast("Anchored at L-", "the anchor's toast")
        b.wait("/1 anchor/.test(document.querySelector('.gv-anchors').innerText)", "the anchors after anchoring")
        last = json.loads(self.p.path("ledger.jsonl.anchors").read_text(encoding="utf-8").strip().splitlines()[-1])
        self.assertEqual(last["seq"], len(self.p.ledger().records()) - 1)      # it vouches for the latest record

        # the mode: enforce and apply the ledger area on this project, signed
        b.click('[data-key="gv-mode:ledger:enforce"]', what="Enforce and apply")
        self.toast("enforce and apply", "the mode's toast")
        self.assertEqual(govern.mode(self.factory, self.p, "ledger")["mode"], "enforce")
        self.check("the ledger view 1440")

        # the IT checks view: a fix button works, signed once, and the row is as it should be after
        self.go(f"#/p/{pid}/itops", "!!document.querySelector('[data-area=\"itops\"] [data-key^=\"gv-fix:itops\"]')",
                "the IT checks fix")
        b.click('[data-area="itops"] [data-key^="gv-fix:itops:coverage"]', what="the IT checks fix")
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.toast("applied", "the fix's toast")
        b.wait("document.querySelector('[data-key=\"gv-item:itops:coverage\"]').dataset.state === 'ok'",
               "the IT checks row ok after the fix")
        self.check("the IT checks view after the fix")

        # the Releases view: the trace, hop by hop, the first unknown hop marked, a hop opening its record
        self.go(f"#/p/{pid}/releases", "document.querySelectorAll('.gv-hop').length === 6", "the delivery trace")
        self.assertEqual(b.eval("document.querySelector('.gv-hop[data-key=\"gv-hop:commit\"]').dataset.state"), "ok")
        self.assertTrue(b.eval("!!document.querySelector('.gv-hop.is-gap')"))
        b.click('[data-key="gv-hop:commit"] .gv-hop-b', what="the commit hop")
        text = b.wait(DRAWER, "the commit hop's drawer")
        self.assertIn("The record", text)
        self.check("the trace's drawer")
        self.close_drawer()

        # a phone: the same pages, nothing sideways
        self.width(390)
        # Rihmasto's own records have a row of their own now (the fix's batch was recorded there): its record of events
        self.go("#/govern", "document.querySelectorAll('.gv-matrix .nvs-row:not(.own)').length === 2 && "
                "!!document.querySelector('.gv-matrix .nvs-row.own')", "the matrix at 390")
        self.check("the governance page 390")
        # an area that does not apply to Rihmasto's own records says so (it once failed to read)
        b.eval("Array.from(document.querySelectorAll('.gv-matrix .nvs-r')).find((r) => r.querySelector('.nvs-row.own'))"
               ".querySelector('.nvs-cell[data-state=\"na\"]').click()")
        text = b.wait(DRAWER, "a cell of Rihmasto's own row that does not apply")
        self.assertNotIn("Could not read", text)
        self.assertIn("does not apply", text)
        self.check("an own cell that does not apply")
        self.close_drawer()
        self.go(f"#/p/{pid}/releases", "document.querySelectorAll('.gv-hop').length === 6", "the trace at 390")
        self.check("the trace 390")

    def test_FR_GOV1_AC_8_your_feedback_fits_a_phone_however_long_a_reports_words(self):
        """SW-shell-1: the trace's change select took its longest option's width (728 px on a 390 px phone)."""
        from kernel import feedback_loop

        feedback_loop.report(self.factory, words="The governance page says nothing useful about the delivery trace "
                             "when the report is long and names many things at once", person=PERSON, persona="developer")
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link()}"})   # a link of its own
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        for scheme in ("light", "dark"):
            b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
            for px in (390, 1440):
                self.width(px)
                self.go("#/feedback", "document.querySelectorAll('.gv-trace .gv-hop').length === 6 && "
                        "document.querySelectorAll('.gv-trace select option').length > 1", f"the trace at {px}")
                # on a phone the page widens to what it holds: the page is as wide as the screen, never wider
                self.assertEqual(b.eval("innerWidth"), px)
                self.assertLessEqual(b.eval("document.querySelector('.gv-trace select').getBoundingClientRect().right"), px)
                self.check(f"your feedback {scheme} {px}")


if __name__ == "__main__":
    unittest.main()
