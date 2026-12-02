"""What a sweep of a real home found on Health and Rihma suggests, in a real browser (headless Chrome over the
DevTools protocol, as tests/test_ui_drive.py): FR-HLT1-AC-10 and FR-FIX1-AC-4.

A project with code whose secret scan counted its hits before weighing them (a setup gap) and whose kind of project
suggests an HTTP probe. Its Health tab says the scan is not measured, never failed, and the 360° sweep says which
suggested checks wait and why (the probe needs an address); an enable the kernel refuses is said with its words,
never swallowed. A list of one area's fixes is numbered 1, 2, 3 as shown, whatever their rank across every area.
After every step: no console error, failed request or CSP violation, every control named, nothing wider than the
screen. Skipped without Chrome or git.
"""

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

import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import isolated_routing  # noqa: E402
from fixes_fakes import AREA, tags_fix  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import fixes, fixes_hub  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.store import Factory  # noqa: E402


class HealthSweepUiTest(unittest.TestCase):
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
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-sweep-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        repo = git_repo(self.tmp / "loans", {"README.md": "# Loans\n"})
        self.loans = attached(self.factory, repo, "Loans")
        self.loans.update_meta(profile="web_service")
        cstore.enable(self.loans, "secrets", person=PERSON, persona="developer")
        cstore.record(self.loans, "secrets", cstore.enabled(self.loans)["secrets"],
                      {"verdict": "failed", "summary": "11 secret finding(s) in the workspace", "evidence": []},
                      person=PERSON, persona="developer", via="person")      # counted before each hit was weighed
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def open(self, route: str, ready: str, what: str) -> None:
        self.browser.eval(f"location.hash = {json.dumps(route)}")
        self.browser.wait(ready, what, timeout=40)

    def test_FR_HLT1_AC_10_a_setup_gap_is_not_measured_and_the_sweep_says_what_waits_and_what_was_refused(self):
        b, pid = self.browser, self.loans.pid
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("light", "Light")
        self.step("the project's Health tab")
        self.open(f"#/p/{pid}/checks", "!!document.querySelector('#hl-list [data-key=\"check:secrets\"]')",
                  "the project's checks")
        verdict = b.eval("document.querySelector('#hl-list [data-key=\"check:secrets\"] [data-verdict]').dataset.verdict")
        self.assertEqual(verdict, "not measured")                             # never "Failed" for a setup gap
        line = b.eval("document.querySelector('#hl-line').textContent")
        self.assertTrue(line.startswith("1 check not measured: Secret scan."), line)
        waiting = b.eval("(document.querySelector('[data-key=\"hl-waiting\"]') || {}).textContent || ''")
        self.assertIn("HTTP probe (needs the address it should call", waiting)
        self.step("an enable the kernel refuses is said, never swallowed")
        from kernel.checks import recommend

        real = recommend.for_project

        def offers_the_probe(project, enabled=()):
            got = real(project, enabled)
            return got | {"ready": ["probe"], "waiting": []}
        with mock.patch.object(recommend, "for_project", offers_the_probe):
            self.open("#/home", "!!document.querySelector('#main')", "away")
            # the button drawn from the patched recommendations: nothing waits there (the one left from the visit before
            # the patch lists three waiting kinds and would enable ci and destinations, which both go through)
            self.open(f"#/p/{pid}/checks", "!!document.querySelector('[data-key=\"hl-rec-360\"]')"
                      " && !document.querySelector('[data-key=\"hl-waiting\"]')", "the sweep button, patched")
            b.click('[data-key="hl-rec-360"]', what="Enable & run recommended")
            b.wait("(document.querySelector('#status') || {}).textContent.includes('Not everything went through')",
                   "the refusal said", timeout=60)
        said = b.eval("document.querySelector('#status').textContent")
        self.assertIn("the HTTP probe needs url", said)
        self.assertNotIn("sweep finished", said)
        b.problems = [p for p in b.problems if "status of 400" not in p[-1]]     # the refused request, said above
        self.narrow()
        self.check()

    def test_FR_FIX1_AC_4_one_areas_fixes_are_numbered_one_two_three_as_shown(self):
        b, pid = self.browser, self.loans.pid
        # two fixes of one area, ranked among every other area's (this project's own suggestions come first)
        mine = [tags_fix([pid], fid="test-area.a", priority="P2", cause="tags-a"),
                tags_fix([pid], fid="test-area.b", priority="P3", cause="tags-b")]
        fixes.register(AREA, lambda factory, project: mine)
        self.addCleanup(fixes.unregister, AREA)
        ranks = [f["rank"] for f in fixes_hub.suggest(self.factory, self.loans) if f["area"] == AREA]
        self.assertNotEqual(ranks, [1, 2])                                  # their ranks across every area
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.step("one area's fixes, numbered as shown")
        b.eval(f"import('/static/fixes.js').then((m) => {{ const box = m.fixesPanel({{ project: {json.dumps(pid)}, "
               "area: 'test-area' }); box.id = 'fx-under-test'; document.body.append(box); })")
        b.wait("!!document.querySelector('#fx-under-test:not([hidden]) .fx-row')", "the area's fixes")
        heads = b.eval("[...document.querySelectorAll('#fx-under-test .fx-top b')].map((x) => x.textContent)")
        self.assertEqual(heads, ["1. Tag the project", "2. Tag the project"])
        self.check()


if __name__ == "__main__":
    unittest.main()
