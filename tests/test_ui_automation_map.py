"""FR-AUM1-AC-7 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

On the fixture home of tests/automation_fixture.py (Loans: an attached repository with two workflows, a git hook,
two checks and one automation that ran; Rooms: read from a machine over ssh, no code): the Automations page counts
what runs by itself, each number opening its list; the coverage has a row for every project, a cell that cannot be
had yet says what it needs, and a suggested one sets the automation up with one click, which turns the cell ok;
the bands place the nightly workflow on the labelled machine and say nothing runs on the ssh machine; a run's mark
opens its trace down to the records it wrote; a project's tab switches to audit only. After every step: no console
error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped without Chrome
or git.
"""

import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import automation_fixture as fx  # noqa: E402
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import automation_map as amap  # noqa: E402
from kernel import automation_mode  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402


def q(text: str) -> str:
    return json.dumps(text)


class AutomationMapUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is not installed")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-aum-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        amap.clear_cache()
        start = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)).replace(microsecond=0)
        self.factory = Factory(self.tmp / "home", clock=FixedClock(start.isoformat().replace("+00:00", "Z")))
        self.w = fx.world(self.factory, self.tmp)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def open(self, route: str, ready: str, what: str) -> None:
        """Open ``route`` and wait for ``ready`` on what it draws: when the hash changes, what the page showed before
        must have been replaced first (a loaded machine otherwise reads the page it is leaving)."""
        self.browser.eval(f"window.__goFrom = location.hash === {q(route)} ? null : document.querySelector('#main > *');"
                          f" location.hash = {q(route)}; true")
        self.browser.wait(f"(!window.__goFrom || document.querySelector('#main > *') !== window.__goFrom) && ({ready})",
                          what, timeout=60)

    def drawer(self, text: str, what: str) -> None:
        self.browser.wait("(() => { const d = document.querySelector('#td-drawer'); return !!d && d.open && "
                          f"d.textContent.includes({q(text)}); }})()", what, timeout=60)

    def close_drawer(self) -> None:
        self.browser.key("Escape", 27)
        self.browser.wait("!document.querySelector('#td-drawer') || !document.querySelector('#td-drawer').open",
                          "the drawer closed")

    def cell(self, title: str, column: str) -> str:
        """A selector for one coverage cell: the row whose header says ``title``, under the heading ``column``."""
        b = self.browser
        n = b.eval("[...document.querySelectorAll('#amx-matrix-h ~ * .nvs-grid .nvs-r, .amx-cov .nvs-grid .nvs-r')]"
                   f".findIndex((r) => (r.querySelector('.nvs-row') || {{}}).textContent === {q(title)})")
        col = b.eval("[...document.querySelectorAll('.amx-cov .nvs-grid .nvs-r:first-child .nvs-col-t')]"
                     f".findIndex((c) => c.textContent === {q(column)})")
        self.assertGreater(n, 0, f"a row for {title}")
        self.assertGreaterEqual(col, 0, f"a column {column}")
        return f".amx-cov .nvs-grid .nvs-r:nth-child({n + 1}) .nvs-cell:nth-of-type({col + 1})"

    def test_FR_AUM1_AC_7_what_runs_where_the_coverage_a_trace_and_a_suggestion_set_up_in_chrome(self):
        b, loans = self.browser, self.w["loans"].pid
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the numbers, every project's row, the bands")
        self.open("#/automations", "!!document.querySelector('.amp-kpis') && !!document.querySelector('.amx-cov .nvs-grid')"
                  " && !!document.querySelector('.amp-grid') && !!document.querySelector('.amr .tl-grid')",
                  "the Automations page with its numbers, coverage, bands and runs")
        rows = b.eval("[...document.querySelectorAll('.amx-cov .nvs-row')].map((r) => r.textContent)")
        self.assertEqual(sorted(rows), ["Loans", "Rooms"])                                # every project
        self.assertIn("2 CI workflows", b.eval("document.querySelector('.amp-said').textContent"))
        b.click('[data-key="amp-kpi:ci"]', what="the CI workflows number")
        self.drawer("Nightly gates", "the list behind the number")
        self.close_drawer()
        bands = b.eval("[...document.querySelectorAll('.amp-band')].map((x) => x.dataset.band + ': ' + x.textContent)")
        self.assertTrue(any(x.startswith("m:build-pc") and "Nightly gates" in x for x in bands), bands)
        self.assertTrue(any(x.startswith("m:build-server") and "Nothing runs on build-server" in x for x in bands), bands)
        self.step("a pill opens why it exists and where it runs")
        b.click('[data-key="amp-pill:AU-001"]', what="the automation's pill")
        self.drawer("Why it exists: set up by", "the automation's drawer")
        self.assertIn("reads GitHub example/loans", b.eval("document.querySelector('#td-drawer').textContent"))
        self.close_drawer()
        self.step("missing data says what it needs")
        b.click(self.cell("Loans", "Tests on each change"), what="Loans' tests on each change")
        self.drawer("map the project's own test runner", "what tests on each change need")
        label = b.eval("[...document.querySelectorAll('#td-drawer a.btn')].map((a) => a.textContent).join('|')")
        self.assertIn("Set it on Health", label)                    # the link says it goes to Health's checks
        self.close_drawer()
        b.click(self.cell("Rooms", "Secret scan"), what="Rooms' secret scan")
        self.drawer("no code attached to scan", "why it does not apply")
        self.close_drawer()
        self.step("a run's mark opens its trace")
        b.click(f'.amr [data-mark="{self.w["run"]}"]', what="the automation's run on the timeline")
        self.drawer("Changed 2 record(s)", "the run's trace")
        rec = b.eval("(document.querySelector('#td-drawer .amt-changed button') || {}).dataset?.key || ''")
        self.assertTrue(rec.startswith(f"amt-rec:{loans}:L-"), rec)
        b.click(f'#td-drawer [data-key="{rec}"]', what="a record the run wrote")
        self.drawer("A record this run wrote", "the record itself, opened from the trace")
        self.close_drawer()
        self.step("a suggestion set up with one click")
        b.click(self.cell("Loans", "A failure reaches a person"), what="Loans' failure to a person")
        self.drawer("Rihma suggests", "the suggestion")
        b.click('#td-drawer [data-control="automations_suggest_accept"]', what="Accept here")
        b.wait("!document.querySelector('#td-drawer').open", "the drawer closed after the set-up", timeout=30)
        self.open("#/home", "!!document.querySelector('#main')", "away")
        self.open("#/automations", "!!document.querySelector('.amx-cov .nvs-grid')", "the page again")
        state = b.eval(f"document.querySelector({q(self.cell('Loans', 'A failure reaches a person'))}).dataset.state")
        self.assertEqual(state, "ok")
        self.step("the project's tab and audit only")
        self.theme("light", "Light")
        self.open(f"#/p/{loans}/automations", "!!document.querySelector('.amn-tab .nvs-strip') && "
                  "!!document.querySelector('[data-key=\"amn-mode:audit\"]')", "Loans' tab with its strip and mode")
        b.click('[data-key="amn-mode:audit"]', what="Audit and trace only")
        b.wait("document.querySelector('[data-key=\"amn-mode:audit\"]') && document.querySelector("
               "'[data-key=\"amn-mode:audit\"]').getAttribute('aria-checked') === 'true'", "audit only chosen",
               timeout=30)
        self.assertEqual(automation_mode.mode(self.w["loans"]), "audit")
        self.narrow()
        self.open(f"#/p/{loans}/automations?run={self.w['run']}", "!!document.querySelector('.amn-tab .amp-grid')",
                  "Loans' tab, narrow")
        self.drawer("Changed 2 record(s)", "the trace opened from its link")
        self.close_drawer()
        self.step("done")


if __name__ == "__main__":
    unittest.main()
