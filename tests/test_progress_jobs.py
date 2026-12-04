"""Live progress for every long job, from the step lines it prints (FR-PRG1-AC-5).

A gate round, a delivery and a Gnomon audit print their steps (``gate: running the suite``) the way an adoption
does; kernel/progress_jobs.py maps each onto its plan and the cockpit's Jobs view carries it as ``live``, through
one map of job kind to adapter (cockpit/progress_routes.py). Ask Rihma's wait shows the seconds it has waited,
never a stage or a percentage nobody measured. The delivery and the audit here are real (a local preview road,
the Gnomon stand-in of tests/gnomon_fakes.py); the gate's signals are the test's own.
"""

import io
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_deliver import DeliveryTestCase  # noqa: E402
from test_gnomon_evals import EvalsCase  # noqa: E402

from cockpit import progress_routes  # noqa: E402
from kernel import gate, progress_jobs  # noqa: E402
from kernel.deliver import deliver  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def states(view: dict, *ids: str) -> list[str]:
    return [view["steps"][i]["state"] for i in ids]


class AdapterTest(unittest.TestCase):
    def test_FR_PRG1_AC_5_a_gate_round_s_lines_map_onto_its_plan_the_last_round_shown(self):
        first = ["gate: running the suite", "gate: checking each criterion against the base",
                 "gate: the verifier tries to break the change"]
        view = progress_jobs.gate(first[:2], "running")
        self.assertEqual(view["kind"], "gate")
        self.assertEqual(states(view, "gate.suite", "gate.trace", "gate.verifier"), ["done", "running", "waiting"])
        self.assertEqual(view["now"], "checking each criterion against the base")
        self.assertEqual(view["estimate"], progress_jobs.NO_ESTIMATE)        # no times: no made-up figure
        again = progress_jobs.gate(first + first[:1], "running")          # a second round: that one is shown
        self.assertEqual(states(again, "gate.suite", "gate.trace", "gate.verifier"), ["running", "waiting", "waiting"])
        done = progress_jobs.gate(first, "done")
        self.assertEqual((done["state"], done["steps_done"]), ("done", 3))

    def test_FR_PRG1_AC_5_a_delivery_s_lines_map_onto_its_plan(self):
        lines = ["deliver: checking the paved roads", "deliver: running build_image", "deliver: running deploy:demo",
                 "deliver: running smoke:demo", "deliver: running holdouts:demo"]
        view = progress_jobs.delivery(lines, "running")
        self.assertEqual(states(view, "deliver.roads", "deliver.build", "deliver.deploy", "deliver.smoke",
                                "deliver.holdouts", "deliver.accept"), ["done", "done", "done", "done", "running",
                                                                        "waiting"])
        ended = progress_jobs.delivery(lines[:3], "failed")
        self.assertEqual((ended["state"], ended["steps"]["deliver.deploy"]["state"],
                          ended["steps"]["deliver.promote"]["state"]), ("failed", "failed", "skipped"))
        explore = progress_jobs.delivery(["deliver: checking the paved roads", "deliver: running build_image",
                                          "deliver: running deploy:preview", "deliver: running smoke:preview"], "done")
        self.assertEqual((explore["state"], explore["steps"]["deliver.accept"]["state"]), ("done", "skipped"))

    def test_FR_PRG1_AC_5_a_delivery_that_ended_on_a_failed_step_or_a_person_never_shows_done(self):
        # the deliver command exits 0 whatever the release reached: the outcome lines say how it ended
        head = ["deliver: checking the paved roads", "deliver: running build_image", "deliver: build_image passed",
                "deliver: running deploy:demo", "deliver: deploy:demo passed", "deliver: running smoke:demo"]
        failed = progress_jobs.delivery(head + ["deliver: smoke:demo failed"], "done")
        self.assertEqual((failed["state"], failed["steps"]["deliver.smoke"]["state"]), ("failed", "failed"))
        self.assertEqual(states(failed, "deliver.build", "deliver.deploy", "deliver.holdouts"),
                         ["done", "done", "skipped"])
        self.assertIn("smoke:demo", failed["why"])
        waits = head + ["deliver: smoke:demo passed", "deliver: running holdouts:demo",
                        "deliver: holdouts:demo passed", "deliver: running owner_acceptance",
                        "deliver: owner_acceptance waiting"]
        waiting = progress_jobs.delivery(waits, "done")
        self.assertEqual((waiting["state"], waiting["steps"]["deliver.accept"]["state"]), ("waiting", "waiting"))
        self.assertIn("person", waiting["now"])
        self.assertEqual(waiting["steps"]["deliver.promote"]["state"], "skipped")
        roads = progress_jobs.delivery(["deliver: checking the paved roads", "deliver: roads waiting"], "done")
        self.assertEqual((roads["state"], roads["steps"]["deliver.roads"]["state"]), ("waiting", "waiting"))
        resumed = progress_jobs.delivery(["deliver: checking the paved roads", "deliver: already passed build_image",
                                          "deliver: already passed deploy:demo", "deliver: already passed smoke:demo",
                                          "deliver: already passed holdouts:demo", "deliver: running owner_acceptance",
                                          "deliver: owner_acceptance passed"], "done")
        self.assertEqual(states(resumed, "deliver.build", "deliver.deploy", "deliver.smoke", "deliver.holdouts",
                                "deliver.accept"), ["done"] * 5)
        self.assertEqual(resumed["state"], "done")
        running = progress_jobs.delivery(head, "running")             # still running: nothing ended yet
        self.assertEqual((running["state"], running["steps"]["deliver.smoke"]["state"]), ("running", "running"))

    def test_FR_PRG1_AC_5_a_gnomon_audit_s_lines_map_onto_its_plan(self):
        lines = ["Gnomon security on shop, asked by Aino as developer", "audit: preparing the workspace",
                 "audit: running Gnomon", "  some output"]
        view = progress_jobs.audit(lines, "running")
        self.assertEqual(states(view, "audit.ready", "audit.run", "audit.read", "audit.record"),
                         ["done", "running", "waiting", "waiting"])
        done = progress_jobs.audit(lines + ["audit: reading what it found", "audit: recording the result"], "done")
        self.assertEqual((done["state"], done["steps_done"]), ("done", 4))

    def test_FR_PRG1_AC_5_every_long_job_kind_carries_live_progress_through_one_map(self):
        folder = Path(tempfile.mkdtemp(prefix="gf-progress-jobs-"))
        self.addCleanup(shutil.rmtree, folder, True)
        log = folder / "job.log"
        cases = {"adopt": ("adopt: fetching the code", "adopt.fetch"),
                 "run": ("gate: running the suite", "gate.suite"),
                 "deliver": ("deliver: running build_image", "deliver.build"),
                 "eval": ("audit: running Gnomon", "audit.run"),
                 "autopilot": ("gate: running the suite", "gate.suite")}
        self.assertEqual(set(progress_routes.ADAPTERS), set(cases))
        for kind, (line, step) in cases.items():
            log.write_text(f"something else\n{line}\n{{\"x\": 1}}\n", encoding="utf-8")
            live = progress_routes.live_progress(kind, "running", log)
            self.assertIsNotNone(live, kind)
            self.assertEqual(live["steps"][step]["state"], "running", kind)
            self.assertEqual(live["estimate"]["left_s"], None)
        self.assertIsNone(progress_routes.live_progress("console", "running", log))   # prints no steps


class GateLinesTest(unittest.TestCase):
    def test_FR_PRG1_AC_5_a_gate_round_prints_its_step_lines(self):
        passed = gate.Signal("tests", "passed", {}, "ok")
        err = io.StringIO()
        with mock.patch.object(gate, "signal_protected", return_value=None), \
                mock.patch.object(gate, "run_suite", return_value={}), \
                mock.patch.object(gate, "signal_tests", return_value=passed), \
                mock.patch.object(gate, "signal_trace", return_value=passed), \
                mock.patch.object(gate, "signal_fail_first", return_value=passed), \
                mock.patch.object(gate.standins, "signal", return_value=[]), \
                mock.patch.object(gate, "signal_verifier", return_value=passed), redirect_stderr(err):
            gate.judge(Path("."), {"requirements": []}, "T-001", "base", "head")
        lines = err.getvalue().splitlines()
        view = progress_jobs.gate(lines, "done")
        self.assertEqual(view["steps_done"], 3, lines)


class DeliveryLinesTest(DeliveryTestCase):
    maturity = "explore"

    def test_FR_PRG1_AC_5_a_delivery_prints_its_step_lines(self):
        self.factory.paved_roads_path.unlink()
        err = io.StringIO()
        with redirect_stderr(err):
            out = deliver(self.project)
        self.assertEqual(out["state"], "done", out)
        view = progress_jobs.delivery(err.getvalue().splitlines(), "done")
        self.assertEqual(states(view, "deliver.roads", "deliver.build", "deliver.deploy", "deliver.smoke"),
                         ["done"] * 4, err.getvalue())


class WaitingDeliveryLinesTest(DeliveryTestCase):
    maturity = "demo"

    def test_FR_PRG1_AC_5_a_delivery_waiting_on_its_owner_and_then_resumed_says_so(self):
        err = io.StringIO()
        with redirect_stderr(err):
            out = deliver(self.project)
        self.assertEqual(out["state"], "waiting", out)
        view = progress_jobs.delivery(err.getvalue().splitlines(), "done")    # the job itself exited 0
        self.assertEqual((view["state"], view["steps"]["deliver.accept"]["state"]), ("waiting", "waiting"),
                         err.getvalue())
        self.decide(out["waiting_on"], "approve", "business_owner")
        err = io.StringIO()
        with redirect_stderr(err):
            done = deliver(self.project)
        self.assertEqual(done["state"], "done", done)
        view = progress_jobs.delivery(err.getvalue().splitlines(), "done")
        self.assertEqual(states(view, "deliver.build", "deliver.deploy", "deliver.smoke", "deliver.holdouts",
                                "deliver.accept"), ["done"] * 5, err.getvalue())
        self.assertEqual(view["state"], "done")


class AuditLinesTest(EvalsCase):
    def test_FR_PRG1_AC_5_a_gnomon_audit_prints_its_step_lines(self):
        row, lines = self.run_eval("security")
        self.assertEqual(row["verdict"], "passed")
        view = progress_jobs.audit(lines, "done")
        self.assertEqual(view["steps_done"], 4, lines)


class ChatWaitTest(unittest.TestCase):
    def test_FR_PRG1_AC_5_ask_rihmas_wait_claims_no_stage_or_percentage_it_did_not_measure(self):
        js = (ROOT / "cockpit" / "static" / "assistant.js").read_text(encoding="utf-8")
        body = js[js.index("function thinkingText"):]
        body = body[:body.index("\n}\n")]
        self.assertIsNone(re.search(r"\d+%", body), body)
        for invented in ("Reading live project context", "Checking"):
            self.assertNotIn(invented, body)
        self.assertIn("Waiting for the answer", body)


if __name__ == "__main__":
    unittest.main()
