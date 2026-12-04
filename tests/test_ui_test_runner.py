"""The one test-runner record on the Assessment view's tests card, in a real browser (FR-TRN1-AC-5).

Headless Chrome over the DevTools protocol, on an attached invented repository whose CI runs its tests in their own
folder (tests/test_runner_record.py ``luru``). A developer reads where its tests run (the CI's command and folder,
said with the file and line, the last result not measured), presses Use what its CI states, sees the record drawn
again as mapped by them, is refused a folder outside the repository at its field, maps two folders to run here,
and, in compliance, is told which personas map a runner. The view is looked at in dark and light, at 1440 and
390 px, with every control named, nothing scrolling sideways and no console error, failed request or CSP
violation. Skipped when Chrome or git is missing.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_assess as ua  # noqa: E402  (the module, so its TestCase is not collected here again)
from console_fakes import attached  # noqa: E402
from test_runner_record import LINE, UNIT, luru  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import roads, runner_record  # noqa: E402
from kernel.store import Factory  # noqa: E402

CARD = '[data-control="test_runner_record"]'


class UiTestRunnerTest(unittest.TestCase):
    step, check, width, theme, sign_in = (ua.UiAssessTest.step, ua.UiAssessTest.check, ua.UiAssessTest.width,
                                          ua.UiAssessTest.theme, ua.UiAssessTest.sign_in)

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome and git are needed")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-runner-")).resolve()
        cls.factory = Factory(cls.tmp / "home")
        cls.project = attached(cls.factory, luru(cls.tmp / "luru"), "Luru")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        roads.stop_started()
        with contextlib.suppress(OSError):
            roads.rmtree(cls.tmp)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-runner")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def open_view(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/assessment"})
        b.wait(f"!!document.querySelector('{CARD} .trn-roots, {CARD} .trn-last')", "the test-runner record read")

    def card_text(self) -> str:
        return self.browser.eval(f"document.querySelector({json.dumps(CARD)}).textContent")

    def said(self, words: str, what: str) -> None:
        self.browser.wait("[...document.querySelectorAll('[role=\"status\"], .toast, #status')].some((x) =>"
                          f" x.textContent.includes({json.dumps(words)}))", what)

    def persona(self, pid: str) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.click(f'label[for="pp-{pid}"]', what=f"the {pid} persona")
        b.click("#pp-done", what="Done in the person menu")

    def test_FR_TRN1_AC_5_a_person_reads_where_the_tests_run_and_maps_them_in_chrome(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.step("read the record")
        self.open_view()
        text = self.card_text()
        self.assertIn(f"stated in .github/workflows/verify.yml:{LINE}", text)
        self.assertIn(UNIT, text)
        self.assertIn("Not measured", text, "no run yet: hatched, never a failure")
        self.assertEqual(b.eval(f"document.querySelector('{CARD} .trn-roots td').textContent"), "agent")
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"trn-use-ci\"]')"), "the CI's proposal")
        self.assertIn("Rihmasto does not run it here yet", text, "nobody mapped a runner: the proposal says so")

        self.step("use what its CI states")
        b.click('[data-key="trn-use-ci"]', what="Use what its CI states")
        self.said("Mapped, signed by", "the proposal mapped, said")
        b.wait(f"(document.querySelector({json.dumps(CARD)}) || {{}}).textContent.includes('mapped by')",
               "the record drawn again as mapped by the person")
        rec = runner_record.record(self.project, look=False)
        self.assertEqual((rec["source"]["kind"], rec["cwd"], rec["runs"]), ("record", "agent", "here"))
        self.assertFalse(b.eval("!!document.querySelector('[data-key=\"trn-use-ci\"]')"), "nothing left to propose")

        self.step("a folder outside the repository")
        b.type("#asp-run-cwd", "../outside")
        b.type("#asp-run-command", UNIT)
        b.click('[data-key="asp-run-save"]', what="Map its test runner")
        b.wait("!document.querySelector('#asp-run-err').hidden", "the refusal at the field")
        self.assertIn("folder inside the repository", b.eval("document.querySelector('#asp-run-err').textContent"))
        self.assertEqual(b.eval("document.querySelector('#asp-run-cwd').getAttribute('aria-invalid')"), "true")
        b.problems.clear()          # the refused request (400) is the point of this step

        self.step("two folders, run here")
        b.type("#asp-run-cwd", "agent")
        b.click('[data-key="asp-run-add"]', what="Add a folder")
        b.type("#asp-run-cwd-1", "web")
        b.type("#asp-run-command-1", "python -m unittest")
        b.click('label[for="asp-run-runs-here"]', what="Here")
        b.click('[data-key="asp-run-save"]', what="Map its test runner")
        self.said("Mapped, signed by", "the two folders mapped, said")
        b.wait(f"document.querySelectorAll('{CARD} .trn-roots tbody tr').length === 2", "both folders in the record")
        rec = runner_record.record(self.project, look=False)
        self.assertEqual([r["cwd"] for r in rec["roots"]], ["agent", "web"])

        self.step("a persona that maps no runner")
        self.persona("compliance")
        self.open_view()
        b.type("#asp-run-command", UNIT)
        b.click('[data-key="asp-run-save"]', what="Map its test runner")
        b.wait("!document.querySelector('#asp-run-err').hidden", "who maps a runner, said")
        self.assertIn("runner is mapped by a developer", b.eval("document.querySelector('#asp-run-err').textContent"))
        b.problems.clear()          # the refused request (403) is the point of this step
        self.persona("developer")

        for theme in ("Dark", "Light"):
            self.width(1440)
            self.theme(theme)
            for px in (1440, 390):
                self.step(f"look {theme.lower()} {px}")
                self.width(px)
                self.open_view()
                b.eval("document.querySelector('#asp-trn-h').scrollIntoView({block: 'start'})")
        self.check()


if __name__ == "__main__":
    unittest.main()
