"""What a sweep of a real home found on the Board and on Data and context, in a real browser (headless Chrome over the
DevTools protocol, as tests/test_ui_drive.py): FR-LND2-AC-10 and FR-DAT1-AC-7 (sweep SW-board-4, SW-adopt-data-5).

A project whose secret scan counted its hits before weighing them: Health has a fix ready, so the Board's next
development step is that fix, and its "Do this now" opens the fix's confirmation right there, as Start here's own
button does, never a long scroll to a list where the fix may sit behind "Show all". On Data and context a clean-up is
offered only to the personas the server lets propose one and only when something can go; anyone else reads who
proposes it. After every step: no console error, failed request or CSP violation, nothing wider than the screen.
Skipped without Chrome or git. Every name is invented.
"""

import json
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

import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from console_fakes import attached, git_repo  # noqa: E402
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import project_scan  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.store import Factory  # noqa: E402

PERSON = shaped.PERSON
CLEANUP = 'button[data-control="data_cleanup"]'


class SweepAdoptUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, check = UI.step, UI.sign_in, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is not installed")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-sweep2-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        repo = git_repo(self.tmp / "loans", {"README.md": "# Loans\n"})
        self.loans = attached(self.factory, repo, "Loans")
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

    def persona(self, persona: str) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.click(f'label[for="pp-{persona}"]', what="the persona")
        b.click("#pp-done", what="Done in the person menu")

    def test_FR_LND2_AC_10_do_this_now_on_the_board_opens_the_fix_s_confirmation_in_place(self):
        b, pid = self.browser, self.loans.pid
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.step("the Board's next development step")
        self.open(f"#/p/{pid}/board", "!!document.querySelector('[data-key=\"dev:next\"]')", "the briefing's next step")
        title = b.eval("document.querySelector('.dv-next-t').textContent")
        b.click('[data-key="dev:next"]', what="Do this now")
        b.wait("!!document.querySelector('dialog[open]')", "the fix's confirmation")
        self.assertEqual(b.eval("location.hash"), f"#/p/{pid}/board")                   # it stays where it was
        self.assertIn(title, b.eval("document.querySelector('dialog[open]').textContent"))
        self.check()

    def test_FR_STA1_AC_13_a_scan_that_read_no_folder_offers_adding_the_folder_on_the_board(self):
        b, away = self.browser, self.factory.new_project("Tuning elsewhere")       # no folder on this computer
        project_scan.scan(away, person=PERSON, persona="developer")
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.step("the Board after a scan that read no folder")
        self.open(f"#/p/{away.pid}/board", "!!document.querySelector('[data-key=\"ob:add-folder\"]')", "Add its folder")
        said = b.eval("document.querySelector('[data-id=\"organic_board\"]').textContent")
        self.assertIn("The scan read no folder", said)
        self.assertNotIn("scan again", said)
        b.click('[data-key="ob:add-folder"]', what="Add its folder")
        b.wait(f"location.hash === '#/p/{away.pid}/overview'", "the Overview, where its folder is added")
        self.check()

    def test_FR_DAT1_AC_7_a_clean_up_is_offered_only_to_who_may_propose_it_and_only_when_something_can_go(self):
        b = self.browser
        self.step("nothing can go: offered to nobody")
        self.sign_in("it")
        self.open("#/data", "!!document.querySelector('[data-id=\"data_cleanup_who\"]')", "the clean-up card")
        self.assertFalse(b.eval(f"!!document.querySelector('{CLEANUP}')"))
        self.assertIn("Nothing can go safely today",
                      b.eval("document.querySelector('[data-id=\"data_cleanup_who\"]').textContent"))
        old = Path(self.factory.home) / "jobs" / "J-old.log"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("an old run\n", encoding="utf-8")
        long_ago = time.time() - 400 * 86400
        os.utime(old, (long_ago, long_ago))
        for persona in ("developer", "business_owner"):
            self.step(f"as {persona}: who proposes it, no button the server refuses")
            self.persona(persona)
            self.open("#/home", "!!document.querySelector('#main')", "away")
            self.open("#/data", "!!document.querySelector('[data-id=\"data_cleanup_who\"]')", "the clean-up card")
            self.assertFalse(b.eval(f"!!document.querySelector('{CLEANUP}')"), persona)
            self.assertIn("Proposed and applied by it or operations",
                          b.eval("document.querySelector('[data-id=\"data_cleanup_who\"]').textContent"))
        self.step("as it: proposed")
        self.persona("it")
        self.open("#/home", "!!document.querySelector('#main')", "away")
        self.open("#/data", f"!!document.querySelector('{CLEANUP}')", "Propose a clean-up")
        b.click(CLEANUP, what="Propose a clean-up")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && t.textContent.includes('CU-0001'); })()",
               "the proposal's toast")
        self.check()


if __name__ == "__main__":
    unittest.main()
