"""Your feedback in a real browser: open items closed together in one signed batch (FR-FBL2-AC-4, AC-7; M-262).

A fixture home holds four reports about Rihmasto: three received and one fixed. A developer ticks Select on two of
the received ones; Close selected asks why first, then closes both with one signature, each move in its history and
one batch record in the ledger; the third stays received and the fixed one keeps its own control. Checked at 1440
and 390 pixels: nothing sideways, every control named, no console error, failed request or CSP violation.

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
from kernel import feedback_commits, feedback_loop  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"


class FeedbackBatchUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-fbl2b-ui-")).resolve()
        clock = FixedClock("2026-11-22T12:00:00Z")
        cls.no_commits = mock.patch.object(feedback_commits, "named", return_value={})
        cls.no_commits.start()
        cls.addClassCleanup(cls.no_commits.stop)
        cls.factory = Factory(cls.tmp / "home", clock=clock)
        cls.factory.new_project("Demo", maturity="demo", mode="mixed")   # not a first run: no welcome dialog
        for words in ("The map shows nothing", "The map is empty again", "Board is slow", "Start here recaps"):
            feedback_loop.report(cls.factory, words=words, person=PERSON, persona="business_owner")
        feedback_loop.update(cls.factory, "FB-0004", state="fixed", by=PERSON, persona="developer",
                             commit="abc1234", summary="Start here gives steps")
        clock.advance(hours=1)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)

    def state(self, fid: str) -> str:
        return next(r for r in feedback_loop.items(self.factory) if r["id"] == fid)["state"]

    def test_FR_FBL2_AC_4_close_selected_in_one_signed_batch(self):
        b = self.browser
        self.sign_in(persona="developer")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/feedback"})
        b.wait("!!document.querySelector('[data-key=\"fbl-batch\"]') && "
               "!!document.querySelector('[data-key=\"fbl-select:FB-0002\"]')", "the batch bar and the boxes", 30)
        self.assertEqual(b.eval("!!document.querySelector('[data-key=\"fbl-select:FB-0004\"]')"), False)  # fixed
        self.check("your feedback with the batch bar")

        b.click('[data-key="fbl-batch"]', what="Close selected, nothing ticked")
        self.toast("Tick Select on the items to close first")
        b.click('[data-key="fbl-select:FB-0001"]', what="Select FB-0001")
        b.click('[data-key="fbl-select:FB-0002"]', what="Select FB-0002")
        b.click('[data-key="fbl-batch"]', what="Close selected, without why")
        self.toast("Say why they are closed")
        self.assertEqual(self.state("FB-0001"), "received")
        b.type('[data-key="fbl-batch-why"]', "duplicates of one map report")
        b.click('[data-key="fbl-batch"]', what="Close selected")
        self.toast("2 moved to closed")
        self.assertEqual([self.state(f) for f in ("FB-0001", "FB-0002", "FB-0003", "FB-0004")],
                         ["closed", "closed", "received", "fixed"])
        batches = [r["event"]["payload"] for r in self.factory.project("_factory").ledger().records()
                   if r["event"]["kind"] == "feedback_batch"]
        self.assertEqual((len(batches), batches[-1]["by"]), (1, PERSON))
        self.phone("your feedback after the batch")


if __name__ == "__main__":
    unittest.main()
