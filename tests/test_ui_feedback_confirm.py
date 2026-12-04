"""Your feedback in a real browser: a fix read from a commit message is confirmed, and a fixed item that still
happens goes back to being fixed with what still happens (FR-FBX1-AC-3; M-252, FB-0001).

A fixture home holds two reports about Rihmasto: FB-0001, which a commit message names as fixed (read, not confirmed),
and FB-0002, which a person marked fixed. A developer confirms FB-0001's fix with one signed click; FB-0002 takes Not
fixed, which asks for what still happens first, and then reads being fixed with the note. Both moves are in the ledger
with the person's name. Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error,
failed request or CSP violation.

Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402
from ui_square_acts import SquareActsUi  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import feedback_loop  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"
NAMED = {"FB-0001": [{"commit": "c" * 40, "at": "2026-11-22T13:00:00+00:00",
                      "subject": "What next answers with steps from the state (FB-0001)"}]}


class FeedbackConfirmUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-fbx-ui-")).resolve()
        clock = FixedClock("2026-11-22T12:00:00Z")
        cls.factory = Factory(cls.tmp / "home", clock=clock)
        cls.factory.new_project("Demo", maturity="demo", mode="mixed")   # not a first run: no welcome dialog
        feedback_loop.report(cls.factory, words="What next answers with a recap", person=PERSON,
                             persona="business_owner")
        feedback_loop.report(cls.factory, words="The map shows nothing", person=PERSON, persona="business_owner")
        feedback_loop.update(cls.factory, "FB-0002", state="fixed", by=PERSON, persona="developer",
                             commit="abc1234", summary="the map reads the lens")
        clock.advance(hours=2)
        cls.named = mock.patch("kernel.feedback_commits.named", return_value=NAMED)
        cls.named.start()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        cls.named.stop()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)

    def row(self, fid: str) -> dict:
        return next(r for r in feedback_loop.items(self.factory) if r["id"] == fid)

    def test_FR_FBX1_AC_3_confirm_fix_and_not_fixed_on_your_feedback_signed(self):
        b = self.browser
        self.sign_in(persona="developer")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/feedback"})
        b.wait("!!document.querySelector('[data-key=\"fbl:FB-0001\"]') && "
               "!!document.querySelector('[data-key=\"fbl-reopen:FB-0002\"]')", "Your feedback with its moves", 30)
        self.assertIn("not confirmed", b.eval("document.querySelector('[data-key=\"fbl:FB-0001\"]').innerText"))
        self.check("your feedback")

        b.click('[data-key="fbl-confirm:FB-0001"]', what="Confirm fix")
        self.toast("confirmed fixed in cccccc")
        self.assertNotEqual(self.row("FB-0001")["fix"].get("confirmed"), False)

        b.click('[data-key="fbl-reopen:FB-0002"]', what="Not fixed, without words")
        self.toast("Say what still happens with FB-0002")
        self.assertEqual(self.row("FB-0002")["state"], "fixed")                   # nothing moved without the note
        b.type('[data-key="fbl-still:FB-0002"]', "the map is still empty after a reload")
        b.click('[data-key="fbl-reopen:FB-0002"]', what="Not fixed")
        self.toast("back to being fixed")
        row = self.row("FB-0002")
        self.assertEqual((row["state"], row["note"], row["history"][-1]["by"]),
                         ("being fixed", "the map is still empty after a reload", PERSON))
        self.phone("your feedback after the moves")


if __name__ == "__main__":
    unittest.main()
