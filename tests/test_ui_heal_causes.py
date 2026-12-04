"""FR-HEAL1-AC-14: open incidents resolved by cause, in a real browser (headless Chrome over the DevTools protocol,
as tests/test_ui_drive.py).

Two projects each have an open incident from the same CI cause, one project also a report. The Incidents page shows
"Open incidents by cause" with the CI group first (2 incidents on 2 projects, its fix), its incidents listed when it
opens; while one project's CI still fails the group's Resolve is held and says why; Close anyway asks for a note.
Once the check passes, Resolve 2 incidents resolves both with one signature (two incident_resolved records, one
incidents_resolved_by_cause in the factory's ledger) and the group leaves the list. Dark at 1440 px, then light at
390 px: no console error, failed request or CSP violation, every control named, nothing wider than the screen.
On a project's tab the resolve closes only that project's incidents of the cause. Skipped when Chrome is not
installed. Written for the integrator: not run in the build worktree.
"""

import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_incident_causes import ci_incident, ci_run  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import incidents as inc  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import Factory  # noqa: E402

GROUP = "cause.ci_failing"
ROW = f".hc-row[data-group=\"{GROUP}\"]"


class HealCausesUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-causes-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        patcher = mock.patch("kernel.models_setup.gnomon_found", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        self.shop = self.factory.new_project("Shop")
        self.loans = self.factory.new_project("Loans")
        self.a = ci_incident(self.factory, self.shop)
        self.b = ci_incident(self.factory, self.loans)
        inc.open_incident(self.factory, kind="report", where="overview", words="the page froze", project=self.shop.pid,
                          person=shaped.PERSON, persona="developer", by="a person")
        ci_run(self.shop, "passed")
        ci_run(self.loans, "failed")
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def incidents(self) -> None:
        if self.browser.eval("location.hash === '#/incidents'"):
            self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
            self.browser.wait("!document.querySelector('.hc-row')", "left incidents")
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/incidents"})
        self.browser.wait("!!document.querySelector('.hc-row')", "the incidents by cause")

    def test_FR_HEAL1_AC_14_incidents_by_cause_resolved_with_one_signature_dark_and_light(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("the groups")
        self.incidents()
        first = b.eval("document.querySelector('.hc-row').dataset.group")
        self.assertEqual(first, GROUP)
        row = b.eval(f"document.querySelector('{ROW}').innerText")
        self.assertIn("2 incidents", row)
        self.assertIn("Fix:", row)
        self.assertIn("still failing on the last run", row.lower())
        self.assertTrue(b.eval(f"document.querySelector('{ROW} [data-key=\"hc-resolve:{GROUP}\"]').disabled"))
        b.click(f"{ROW} .hc-more summary", what="its incidents")
        links = b.eval(f"Array.from(document.querySelectorAll('{ROW} .hc-more a')).map((a) => a.getAttribute('href'))")
        self.assertIn(f"#/p/{self.shop.pid}/incidents/{self.a['id']}", links)
        self.check()
        self.step("close anyway asks why")
        b.click(f'[data-key="hc-anyway:{GROUP}"]', what="Close anyway, saying why")
        b.wait("!!document.querySelector('#modal #hc-note')", "the note dialog")
        b.click('#modal .modal-head .icon-btn', what="Close")
        self.step("the check passes: resolve both with one signature")
        ci_run(self.loans, "passed")
        self.incidents()
        b.wait(f"!document.querySelector('{ROW} [data-key=\"hc-resolve:{GROUP}\"]').disabled", "Resolve offered")
        b.click(f'[data-key="hc-resolve:{GROUP}"]', what="Resolve 2 incidents")
        b.wait("!!document.querySelector('#modal #hc-note')", "the note dialog")
        b.type("#hc-note", "the flaky fixture is fixed")
        b.click('[data-key="hc-note:ok"]', what="Resolve")
        b.wait(f"!document.querySelector('{ROW}')", "the CI group gone")
        self.assertEqual({inc.get(self.factory, i)["state"] for i in (self.a["id"], self.b["id"])}, {"fixed"})
        logged = factory_project(self.factory).ledger().of_kind("incidents_resolved_by_cause")
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0]["event"]["payload"]["person"], shaped.PERSON)
        self.step("light and narrow")
        self.theme("light", "Light")
        self.narrow()
        self.incidents()
        self.check()

    def test_FR_HEAL1_AC_14_on_a_projects_tab_resolve_closes_only_that_projects_incidents(self):
        b = self.browser
        ci_run(self.loans, "passed")                    # unscoped, Loans' incident would close too
        self.step("sign in")
        self.sign_in("developer")
        self.step("Shop's incidents by cause")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.shop.pid}/incidents"})
        b.wait(f"!!document.querySelector('{ROW}')", "Shop's incidents by cause")
        self.assertIn("1 incident", b.eval(f"document.querySelector('{ROW}').innerText"))
        b.click(f'[data-key="hc-resolve:{GROUP}"]', what="Resolve 1 incident")
        b.wait("!!document.querySelector('#modal #hc-note')", "the note dialog")
        b.type("#hc-note", "pinned the runner")
        b.click('[data-key="hc-note:ok"]', what="Resolve")
        b.wait(f"!document.querySelector('{ROW}')", "Shop's CI group gone")
        self.assertEqual(inc.get(self.factory, self.a["id"])["state"], "fixed")
        self.assertEqual(inc.get(self.factory, self.b["id"])["state"], "open")
        payload = factory_project(self.factory).ledger().of_kind("incidents_resolved_by_cause")[-1]["event"]["payload"]
        self.assertEqual((payload["project"], payload["ids"]), (self.shop.pid, [self.a["id"]]))
        self.check()


if __name__ == "__main__":
    unittest.main()
