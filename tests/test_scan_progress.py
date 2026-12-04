"""A scan's live progress, read by its route and by Ask Rihma (FR-STA1-AC-23).

The scan route registers the project's "scan" job (kernel/progress.py); GET .../scan/progress answers its plan and
steps from a cursor, during a scan (a reporter driven by hand here) and after one (a real POST /scan). No scan since
the cockpit started is None, never an empty plan. Every name here is invented.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import status_fakes as sf  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import progress as kprogress  # noqa: E402
from kernel import scan_readiness_chat  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class ProgressRouteTest(CockpitTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Bookings")

    def url(self, since=0):
        return f"/api/projects/{self.p.pid}/scan/progress?since={since}"

    def test_FR_STA1_AC_23_no_scan_running_is_none_never_an_empty_plan(self):
        self.assertIsNone(kprogress.live(kprogress.key_for(self.p, "scan")))   # a new project's own key
        status, out, _ = self.call("GET", self.url())
        self.assertEqual(status, 200, out)
        self.assertIsNone(out["progress"])
        said = scan_readiness_chat.answer(self.factory, "how far is the scan?", self.p, "developer")
        self.assertIn("No scan of Bookings is running", said["answer"])

    def test_FR_STA1_AC_23_the_route_answers_plan_and_steps_during_a_scan_and_the_cursor_works(self):
        rep = kprogress.register(kprogress.key_for(self.p, "scan"), kprogress.Reporter("scan", "Scanning Bookings"))
        rep.plan([kprogress.group("read", "Read", [kprogress.step("folders", "Read the folders"),
                                                   kprogress.step("agents", "Read the agents' to-dos")])])
        rep.start("folders")
        status, out, _ = self.call("GET", self.url())
        got = out["progress"]
        self.assertEqual((got["state"], got["steps_total"], got["steps_done"]), ("running", 2, 0))
        self.assertIn("folders", got["steps"])
        cursor = got["cursor"]
        rep.done("folders")
        status, out, _ = self.call("GET", self.url(cursor))
        later = out["progress"]
        self.assertNotIn("plan", later)                                  # only what changed after the cursor
        self.assertEqual([e["step"] for e in later["events"] if e.get("step")], ["folders"])
        self.assertEqual(later["steps_done"], 1)
        said = scan_readiness_chat.answer(self.factory, "how far is the scan?", self.p, "developer")
        self.assertIn("1 of 2 steps done", said["answer"])
        self.assertEqual(said["navigate"]["control"], "scan_progress")
        status, bad, _ = self.call("GET", self.url("x%27%20or%201"))
        self.assertEqual(status, 200)
        self.assertIn("plan", bad["progress"])                           # a bad cursor reads from the start

    def test_FR_STA1_AC_23_after_a_real_scan_the_progress_says_done_with_every_step(self):
        main = sf.main_repo(self.tmp / "bookings")
        self.p.update_meta(source_kind="adopted", upstream=str(main))
        self.p.write("adopted.json", {"source": str(main), "source_kind": "path", "default_branch": "main"})
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/scan", DANA)
        self.assertEqual(status, 200, out)
        status, got, _ = self.call("GET", self.url())
        prog = got["progress"]
        self.assertEqual(prog["state"], "done")
        self.assertEqual(prog["steps_done"], prog["steps_total"])
        self.assertGreater(prog["steps_total"], 0)
