"""The board sweep's review (2026-12-01): an accepted change found not applied by a run that kept it only in its own
job log is said as not applied at once, on the Board and on the posture rows.

Invented records only; nothing here reads a real project.
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FixedClock  # noqa: E402

from kernel.store import Factory  # noqa: E402


class RunLogOutcomeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-sweep-review-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock())

    def test_FR_BRG1_AC_5_a_run_that_kept_not_applied_only_in_its_job_log_is_read_from_it(self):
        from kernel import agent_channel as ch
        from kernel import change_outcome, devboard
        from kernel.canon import Canon

        p = self.factory.new_project("Agents", mode="mixed", maturity="demo")
        canon = Canon(p)
        change = canon.card("change", "Turn on the audit log")
        canon.decide(change["id"], "accept", person="Aino Example", persona="business_owner")
        msg = ch.post(p, author=ch.person("Aino Example", "developer"), kind="handoff", text="Run it with Gnomon")
        p.log("agent_handoff", {"to": "gnomon", "via": "run", "person": "Aino Example", "persona": "developer",
                                "change": None, "filed": change["id"], "runner": "gnomon", "message": msg["id"]})
        jobs = self.factory.home / "jobs"
        jobs.mkdir()
        why = f"the amendment for {change['id']} changed nothing"
        (jobs / "run-1.log").write_text(json.dumps({"state": "waiting", "history": [
            {"change_not_applied": {"card": change["id"], "why": why}}]}), encoding="utf-8")
        # the log path is the one written where the home was then: only its name is used, beside jobs.json
        (jobs / "jobs.json").write_text(json.dumps([
            {"id": "J-0001-1", "kind": "run", "project": p.pid, "log": "D:\\elsewhere\\jobs\\run-1.log",
             "started": "2026-11-22T11:00:00Z", "ended": {"state": "done", "code": 0}}]), encoding="utf-8")
        card = next(c for c in devboard.board(p)["cards"] if c["id"] == msg["id"])
        self.assertEqual(card["lane"], "blocked")
        self.assertIn("accepted but not applied: " + why, card["why"])
        self.assertTrue(change_outcome.said(p, change["id"]).startswith("accepted, not applied"))
        p.log("change_applied", {"card": change["id"], "class": "change_request", "changed": ["R-1"]})
        self.assertEqual(change_outcome.outcome(p, change["id"])["state"], "applied")     # the ledger is newer


if __name__ == "__main__":
    unittest.main()
