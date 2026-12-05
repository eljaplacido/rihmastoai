"""FR-SWP1: the write sweep (tools/write_sweep.py) on a `rihmasto demo` home, offline.

It copies the home (never writing the original, never working under the live home), presses every Ask Rihma
operation through the cockpit's routes signed by a test person and persona, asks Ask Rihma for each in the control's
own words, and reads every view. Here it must find no failed operation, no unsigned write and no view answering with an
error; what it did not press says one of the closed reasons of tools/write_sweep_args.py."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import write_sweep as sweep  # noqa: E402
import write_sweep_args as sweep_args  # noqa: E402
import write_sweep_outside as sweep_outside  # noqa: E402
import write_sweep_table as sweep_table  # noqa: E402

from kernel import assistant_ops  # noqa: E402
from kernel.demo import build_demo  # noqa: E402
from kernel.store import HOME_ENVS  # noqa: E402

FLOOR_PRESSED = 85        # of the operations, pressed and passed on the demo home (96 when written)
FLOOR_CHAT = 45           # proposed by Ask Rihma from the control's own words (53 when written)
# What the sweep does not press on a `rihmasto demo` home, each for its reason in the report: reaching outside the
# copy (tools/write_sweep_args.py NOT_HERE), or no such record in the demo. A resolver that reads nothing would add to
# it, so a change here is a decision.
NOT_PRESSED_ON_DEMO = {
    # outside the copy: this machine's programs, a network service, a code host or an identity provider
    "check_destinations", "check_integrations", "ide_connect", "sync_upstream", "test_connection", "use_local_model",
    "run_role_evals", "open_fix_pr", "fetch_idp_keys", "test_model",
    # no such record in the demo home
    "mark_secret", "remind_rotation", "hitl_send", "actions_decide_batch", "observe_suggestion", "use_old_plan",
    "start_task", "mark_task_done", "hand_off_task", "mark_check_secret", "link_handoff", "connect_signal_source",
    "read_signal_source", "cancel_batch", "settle_channel_proposal", "eval_finding_change", "apply_cleanup",
    "settle_feedback", "approve_remedy", "retire_remedy", "resolve_incident", "prepare_fix", "set_people_role",
    "set_user_active", "remove_part", "revoke_delegation",
    "retire_demo_marker",   # the demo home's marker is its own, never a leftover beside projects of its own
    # the demo home has no incident open, no group of related projects, no epic of a project's own in its scan, no
    # connection in its code its plan leaves out, and no folder where work happened that no project claims
    "resolve_cause_incidents", "join_project_group", "dismiss_project_group", "link_own_epic",
    "declare_detected_integration", "dismiss_detected_integration", "dismiss_folder",
    # its scans hold no card (so nothing to move, accept, dismiss or restore on the Board), no signal fixed, closed
    # or marked noise (so nothing to reopen, unmark or try in a build), one theme only (nothing to merge it into) and
    # no feedback item fixed (nothing to move back)
    "move_board_card", "unmove_board_card", "accept_scan_proposals", "accept_scan_sources", "dismiss_scan_proposal",
    "dismiss_scan_source", "restore_scan_proposal", "reopen_signal", "unmark_signal", "try_confirm", "try_reopen",
    "reopen_feedback",
    # the build areas of 2026-12-02: outside the copy (a machine over ssh, a deployment's address, the code host) ...
    "read_machine_copy", "adopt_from_machine", "check_deployment", "follow_cloud_agents", "reply_cloud_output",
    # ... and no push token made for an insight feed, and no insight that came in for no project
    "revoke_insight_token", "route_insights",
    # >>> agent-connect-hooks: the demo home has no coding agent session (so nothing to pause or let carry on), and
    # resuming one headless runs the agent's own program here (NOT_HERE "machine")
    "hold_session", "resume_session", "resume_headless",
    # <<< agent-connect-hooks
    # >>> w5-board: no card in its scans, so nothing on a linked board differs to push, and nothing to settle or
    # ignore before an export is imported (tools/write_sweep_board.py)
    "push_external_board", "resolve_board_conflict",
    # <<< w5-board
    # context-knowledge-graph (w5): no project of the demo home maps a requirements source of its own, so none has
    # own requirements to import into its contract (tests/test_own_vs_contract.py imports them)
    "import_own_requirements",
    # >>> data-review-charts-walkthrough: the demo home is new, so no job log or snapshot is old enough to go
    "propose_cleanup",
    # <<< data-review-charts-walkthrough
    # Health's acts (FR-HLT2): naming the CI check's repository runs it once after, reading GitHub
    "set_ci_repo",
    # governance, feedback and teams: the demo home's feedback has no item read fixed (nothing to confirm working),
    # research reads public sources on the internet, and no Telegram reply waits to be accepted
    "confirm_feedback", "run_research", "accept_telegram_reply",
    # the first notification channel (FR-NOT1): a test notice reaches its receiver (outside the copy)
    "test_channel",
    # stage 8 and the model register (FR-STG8, FR-MLO1): no demo project is at stage 7 with a release in production,
    # no incident is open, and no model version ran in production before the one that runs
    "move_to_maintain", "state_incident_cause", "rollback_model_version",
}
# >>> w5-agent-delivery-asks: the demo home has no running session of a coding agent (a hand-off goes into one), its
# one nudge is fresh and still sent (sent again once withdrawn, stalled or unanswered for 30 min) and nothing answered
NOT_PRESSED_ON_DEMO |= {"handoff_session", "resend_nudge", "reply_nudge"}
# <<< w5-agent-delivery-asks
READ_PROBES = {("--version",), ("--help",), ("key", "list")}   # a tool's version, its help, the names of its keys
TIMED = {"cancel_assessment"}   # pressed only while an assessment runs: either way is right


def fingerprint(home: Path) -> dict[str, str]:
    return {str(p.relative_to(home)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(home.rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


class SweepTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="gf-sweep-"))
        cls.home = cls.tmp / "demo"
        build_demo(cls.home, echo=lambda *a, **k: None)
        cls.before = fingerprint(cls.home)
        # the user's own places outside a home, as this machine names them: the sweep must never write them
        cls.user_lanes, cls.user_keys = cls.tmp / "user-gf-lanes", cls.tmp / "user-keys" / "secrets.json"
        clean = {k: v for k, v in os.environ.items() if k not in HOME_ENVS}
        clean.update(GF_LANES=str(cls.user_lanes), RIHMASTO_SECRETS_FILE=str(cls.user_keys))
        cls.programs, cls.urls = [], []
        popen, opener = subprocess.Popen.__init__, urllib.request.OpenerDirector.open

        def program(self, args, *a, **k):
            argv = [str(x) for x in args] if isinstance(args, (list, tuple)) else str(args).split()
            cls.programs.append((Path(argv[0]).stem.lower(), tuple(argv[1:3])))
            return popen(self, args, *a, **k)

        def url(self, req, *a, **k):
            cls.urls.append(req if isinstance(req, str) else req.full_url)
            return opener(self, req, *a, **k)

        with mock.patch.dict(os.environ, clean, clear=True), mock.patch.object(subprocess.Popen, "__init__", program),                 mock.patch.object(urllib.request.OpenerDirector, "open", url):
            cls.report = sweep.run(cls.home, into=cls.tmp)
            cls.after_env = {k: os.environ.get(k) for k in ("GF_LANES", "RIHMASTO_SECRETS_FILE", "RIHMA_AGENTS_HOME")}
        cls.json, cls.md = sweep.write_report(cls.report, cls.tmp / "report")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def rows(self, result):
        return [r for r in self.report["operations"] if r["result"] == result]

    def test_FR_SWP1_AC_1_every_operation_is_pressed_signed_and_read_back_on_a_copy_or_says_why_not(self):
        s = self.report["summary"]
        self.assertEqual(s["operations"], len(assistant_ops.OPS))
        failed = [(r["op"], r["why"]) for r in self.rows("failed")]
        self.assertEqual(failed, [], "an operation the cockpit offers failed or wrote unsigned")
        self.assertGreaterEqual(s["passed"], FLOOR_PRESSED)
        for r in self.rows("passed"):
            self.assertTrue(r["signed"], r["op"])
            self.assertTrue(200 <= r["status"] < 300, r["op"])
            self.assertIn(r["persona"], ("developer", "it", "product_owner", "business_owner", "operations",
                                         "compliance", "ai_architect"), r["op"])
        self.assertGreater(s["read_back_changed"], s["passed"] * 3 // 4, "most writes are read back changed")
        reasons = set(sweep_args.WHY.values())
        for r in self.rows("not_pressed"):
            self.assertTrue(any(r["why"].startswith(w) for w in reasons) or r["why"].startswith("its check refused"),
                            (r["op"], r["why"]))
            self.assertNotIn("has no arguments", r["why"], f"{r['op']}: add its arguments to write_sweep_table.py")
        self.assertEqual(sorted(set(sweep_args.NOT_HERE.values())), ["machine", "outside"])

    def test_FR_SWP1_AC_1_the_original_home_is_never_written_and_the_live_home_is_refused(self):
        self.assertEqual(fingerprint(self.home), self.before, "the sweep only read the home it was given")
        work = Path(self.report["home"])
        self.assertNotEqual(work.resolve(), self.home.resolve())
        live = self.tmp / "live"
        (live / "projects").mkdir(parents=True)
        with self.assertRaises(sweep.Refused):
            sweep.copy_home(self.home, into=live, environ={"RIHMASTO_HOME": str(live)})
        with self.assertRaises(sweep.Refused):
            sweep.guard(self.home / "inside", self.home, None)
        with self.assertRaises(sweep.Refused):
            sweep.copy_home(self.tmp / "report")                       # not a home: no projects folder
        with self.assertRaises(sweep.Refused), mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(live)}):
            sweep.run(live, copy=False)                                 # a home under the live home, swept in place

    def test_FR_SWP1_AC_1_nothing_outside_the_copy_is_written_or_called(self):
        self.assertFalse(self.user_lanes.exists(), "the user's lanes root (GF_LANES, else ~/gf-lanes) is never written")
        self.assertFalse(self.user_keys.exists(), "the user's stored keys are never written")
        beside = Path(self.report["home"]).parent / "outside"
        for name, where in self.report["outside"].items():
            self.assertTrue(Path(where).resolve().is_relative_to(beside.resolve()), name)
        self.assertEqual(self.after_env, {"GF_LANES": str(self.user_lanes), "RIHMASTO_SECRETS_FILE": str(self.user_keys),
                                          "RIHMA_AGENTS_HOME": None}, "the environment is put back after the sweep")
        # git, in the copy's lanes; else only what reads which tools this machine has (Ask Rihma's answers do)
        ran = sorted({(name, argv) for name, argv in self.programs if name != "git" and argv not in READ_PROBES})
        self.assertEqual(ran, [], "no program of this machine runs but git and the read-only probes")
        hosts = {urllib.parse.urlsplit(u).hostname for u in self.urls}
        self.assertLessEqual(hosts, {"127.0.0.1"}, "the only requests are to the cockpit the sweep started")
        reach = {"ide_connect", "check_destinations", "check_integrations", "test_connection", "sync_upstream"}
        self.assertEqual([r["op"] for r in self.report["operations"] if r["op"] in reach and r["result"] != "not_pressed"],
                         [], "an operation that reaches this machine's programs or a service is never pressed")
        setup = next(r for r in self.report["operations"] if r["op"] == "setup_step")
        self.assertNotIn(setup.get("call", "").rsplit("/", 1)[-1], sweep_table.SETUP_OUTSIDE, setup)
        with self.assertRaises(sweep.Refused):
            with sweep_outside.beside(Path(ROOT) / "not-temp" / "home", sweep.Refused):
                pass

    def test_FR_SWP1_AC_1_the_operations_not_pressed_on_the_demo_home_are_exactly_these(self):
        not_pressed = {r["op"] for r in self.rows("not_pressed")} - TIMED
        self.assertEqual(not_pressed, NOT_PRESSED_ON_DEMO, "a resolver that reads nothing hides an operation: "
                                                          "change this set only for a reason")
        for r in self.rows("not_pressed"):
            if r["op"] in sweep_args.NOT_HERE:
                self.assertTrue(r["why"].startswith(sweep_args.WHY[sweep_args.NOT_HERE[r["op"]]]), r)

    def test_FR_SWP1_AC_2_ask_rihma_proposes_the_same_operation_to_the_same_route(self):
        pressed = [r for r in self.report["operations"] if r.get("chat")]
        proposed = [r for r in pressed if r["chat"].get("proposed")]
        self.assertGreaterEqual(len(proposed), FLOOR_CHAT)
        for r in proposed:
            self.assertTrue(r["chat"]["same_route"], r["op"])
        for r in pressed:
            self.assertNotIn("the answer failed", r["chat"].get("why", ""), r["op"])
        own_words = [r["op"] for r in pressed if r["op"] in sweep_args.SAID and r["result"] == "passed"]
        missed = [op for op in own_words if not next(r for r in pressed if r["op"] == op)["chat"].get("proposed")]
        self.assertEqual(missed, [], "said in the sweep's own words, Ask Rihma proposes each")

    def test_FR_SWP1_AC_3_every_view_reads_content_or_its_empty_state_and_the_report_is_written(self):
        views = self.report["views"]
        self.assertEqual([(v["view"], v["why"]) for v in views if v["result"] != "passed"], [])
        self.assertGreaterEqual(len(views), 60)
        doc = json.loads(self.json.read_text(encoding="utf-8"))
        self.assertEqual(doc["kind"], "write_sweep")
        self.assertEqual(len(doc["results"]), len(self.report["operations"]) + len(views))
        self.assertEqual({r["status"] for r in doc["results"]} - {"passed", "not_pressed"}, set())
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("# Write sweep", text)
        self.assertIn("| set_tags | passed |", text)
        self.assertFalse(sweep.failed(self.report))
        self.assertTrue(sweep.failed({"summary": {**self.report["summary"], "failed": 1}}))


class ResolverTest(unittest.TestCase):
    """The resolvers alone: a Set up item that reaches outside the copy is never pressed, and a resolver's own failure
    is reported as failed, never as nothing to act on."""

    def test_FR_SWP1_AC_1_set_up_never_presses_an_item_that_reaches_outside_the_copy(self):
        project = mock.Mock(pid="p-1", factory=None)
        for item, reason in (("ai_tools", "machine"), ("destinations", "outside")):
            offered = {"items": [{"id": item, "state": "offered", "action": {"kind": "do"}}]}
            with mock.patch("kernel.project_setup.checklist", return_value=offered),                     self.assertRaises(sweep_args.NotPressed) as said:
                sweep_table._offered(project)
            self.assertTrue(str(said.exception).startswith(sweep_args.WHY[reason]), item)
        offered = {"items": [{"id": "ai_tools", "state": "offered", "action": {"kind": "do"}},
                             {"id": "outputs", "state": "offered", "action": {"kind": "do"}}]}
        with mock.patch("kernel.project_setup.checklist", return_value=offered):
            self.assertEqual(sweep_table._offered(project), "outputs")

    def test_FR_SWP1_AC_1_a_resolver_that_fails_is_a_failure_not_nothing_to_act_on(self):
        def broken(factory):
            raise RuntimeError("a reader changed its shape")

        with mock.patch.dict(sweep_table.TABLE, {"set_tags": broken}),                 self.assertRaises(sweep_args.ResolverFailed) as said:
            sweep_args.resolve(mock.Mock(), "set_tags")
        self.assertIn("resolver RuntimeError: a reader changed its shape", str(said.exception))


if __name__ == "__main__":
    unittest.main()
