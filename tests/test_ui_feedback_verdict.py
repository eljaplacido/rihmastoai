"""Your feedback in a real browser: a person's verdict on each item (FR-FBL2-AC-1, AC-2, AC-3, AC-7; M-105).

A fixture home holds three reports about Rihmasto: FB-0001 marked fixed by a person, FB-0002 received, FB-0003 closed
as won't fix. A developer presses It works, close it on FB-0001 (closed, confirmed by them, a Done mark); Close on
FB-0002 asks why first, then closes it with the reason; Reopen on FB-0003 asks what still happens first, then puts it
back to received with the note. Every move is in the ledger with the person's name. Checked at 1440 and 390 pixels:
nothing sideways, every control named, no console error, failed request or CSP violation.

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


class FeedbackVerdictUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-fbl2-ui-")).resolve()
        clock = FixedClock("2026-11-22T12:00:00Z")
        cls.no_commits = mock.patch.object(feedback_commits, "named", return_value={})
        cls.no_commits.start()
        cls.addClassCleanup(cls.no_commits.stop)
        cls.factory = Factory(cls.tmp / "home", clock=clock)
        cls.factory.new_project("Demo", maturity="demo", mode="mixed")   # not a first run: no welcome dialog
        for words in ("The map shows nothing", "Start here recaps the status", "The bell rings twice"):
            feedback_loop.report(cls.factory, words=words, person=PERSON, persona="business_owner")
        feedback_loop.update(cls.factory, "FB-0001", state="fixed", by=PERSON, persona="developer",
                             commit="abc1234", summary="the map reads the lens")
        feedback_loop.update(cls.factory, "FB-0003", state="won't fix", by=PERSON, persona="developer",
                             note="the bell is meant to ring for each project")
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

    def row(self, fid: str) -> dict:
        return next(r for r in feedback_loop.items(self.factory) if r["id"] == fid)

    def test_FR_FBL2_AC_7_works_close_and_reopen_on_your_feedback_signed(self):
        b = self.browser
        self.sign_in(persona="developer")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/feedback"})
        b.wait("!!document.querySelector('[data-key=\"fbl-works:FB-0001\"]') && "
               "!!document.querySelector('[data-key=\"fbl-close:FB-0002\"]') && "
               "!!document.querySelector('[data-key=\"fbl-reopen-closed:FB-0003\"]')", "the verdict controls", 30)
        self.check("your feedback with verdicts")

        b.click('[data-key="fbl-works:FB-0001"]', what="It works, close it")
        self.toast("FB-0001 closed: it works")
        row = self.row("FB-0001")
        self.assertEqual((row["state"], row["fix"]["confirmed"], row["fix"]["confirmed_by"]), ("closed", True, PERSON))
        b.wait("(document.querySelector('[data-key=\"fbl-verdict:FB-0001\"]') || {}).innerText"
               " && document.querySelector('[data-key=\"fbl-verdict:FB-0001\"]').innerText.includes('Done')",
               "the Done mark", 15)

        b.click('[data-key="fbl-close:FB-0002"]', what="Close, without a reason")
        self.toast("Say why FB-0002 is closed without a fix")
        self.assertEqual(self.row("FB-0002")["state"], "received")              # nothing moved without why
        b.type('[data-key="fbl-close-why:FB-0002"]', "a duplicate of FB-0001")
        b.click('[data-key="fbl-close:FB-0002"]', what="Close")
        self.toast("FB-0002 closed, with your reason")
        row = self.row("FB-0002")
        self.assertEqual((row["state"], row["note"], row["history"][-1]["by"]),
                         ("closed", "a duplicate of FB-0001", PERSON))

        b.click('[data-key="fbl-reopen-closed:FB-0003"]', what="Reopen, without words")
        self.toast("Say what still happens with FB-0003")
        b.type('[data-key="fbl-reopen-why:FB-0003"]', "it rings twice for the same project")
        b.click('[data-key="fbl-reopen-closed:FB-0003"]', what="Reopen")
        self.toast("FB-0003 is received again")
        row = self.row("FB-0003")
        self.assertEqual((row["state"], row["note"]), ("received", "it rings twice for the same project"))
        hows = [r["event"]["payload"].get("how") for r in self.factory.project("_factory").ledger().records()
                if r["event"]["kind"] == "feedback_state"]
        self.assertEqual(hows[-3:], ["confirmed", "closed", "reopened"])
        self.phone("your feedback after the verdicts")


if __name__ == "__main__":
    unittest.main()
