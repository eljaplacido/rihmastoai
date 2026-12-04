"""The feedback loop you can see (FR-FBL1): reported, taken, fixed in a commit, live here, said back."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import feedback_loop, feedback_loop_chat  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402


def head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


class LoopTest(FactoryTestCase):
    def test_FR_FBL1_AC_1_a_report_is_taken_fixed_in_a_commit_and_said_to_be_live_here(self):
        item = feedback_loop.report(self.factory, words="The map shows nothing under Needs attention",
                                    person="Aino", persona="business_owner", source="chat")
        self.assertEqual((item["id"], item["state"]), ("FB-0001", "received"))
        feedback_loop.update(self.factory, item["id"], state="being fixed", by="claude-code for Aino")
        here = head()                                        # empty outside a git checkout (an exported tree)
        commit = here or "0123456789abcdef0123456789abcdef01234567"
        done = feedback_loop.update(self.factory, item["id"], state="fixed", by="claude-code for Aino", commit=commit,
                                    summary="the attention list ignores the lens")
        self.assertEqual(done["state"], "fixed")
        if here:                                             # a git checkout: its own HEAD runs here
            self.assertTrue(done["live"])
        line = feedback_loop.said(feedback_loop.items(self.factory)[0])
        self.assertIn("the attention list ignores the lens", line)
        self.assertEqual([h["state"] for h in feedback_loop.items(self.factory)[0]["history"]],
                         ["received", "being fixed", "fixed"])
        kinds = [r["event"]["kind"] for r in self.factory.project("_factory").ledger().records()]
        self.assertEqual((kinds.count("feedback_reported"), kinds.count("feedback_state")), (1, 2))
        feedback_loop.update(self.factory, item["id"], state="being fixed", by="Aino", persona="developer")
        moved = self.factory.project("_factory").ledger().of_kind("feedback_state")[-1]["event"]["payload"]
        self.assertEqual((moved["by"], moved["persona"]), ("Aino", "developer"))   # signed as any cockpit write

    def test_FR_FBL1_AC_2_a_fix_names_its_commit_and_only_a_person_says_wont_fix_with_why(self):
        item = feedback_loop.report(self.factory, words="Health says nothing useful", person="Aino",
                                    persona="business_owner")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.update(self.factory, item["id"], state="fixed", by="claude-code")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.update(self.factory, item["id"], state="won't fix", by="claude-code", note="no")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_loop.report(self.factory, words="x" * 10, person="factory", persona="business_owner")
        out = feedback_loop.update(self.factory, item["id"], state="won't fix", by="Aino", persona="business_owner",
                                   note="covered by FB-0002")
        self.assertEqual(out["state"], "won't fix")

    def test_FR_FBL1_AC_3_ask_rihma_records_feedback_on_confirmation_and_says_where_each_stands(self):
        got = feedback_loop_chat.answer(self.factory, "feedback: the Square asks me to add signals by hand", None,
                                        "business_owner")
        self.assertEqual(got["propose"][0]["args"]["op"], "report_feedback")
        self.assertIn("Square", got["propose"][0]["args"]["words"])
        feedback_loop.report(self.factory, words="Health lists failures without meaning", person="Aino",
                             persona="business_owner")
        status = feedback_loop_chat.answer(self.factory, "what happened to my feedback?", None, "business_owner")
        self.assertIn("FB-0001", status["answer"])
        self.assertIn("1 received", status["answer"])
        self.assertIsNone(feedback_loop_chat.answer(self.factory, "how do I pause the project?", None, "developer"))


class SquareReportTest(FactoryTestCase):
    """"What happened to my report?" without an id: the person's own reports on the Square first."""

    def test_FR_FBL1_AC_6_my_report_without_an_id_answers_the_persons_square_reports_in_a_project_and_globally(self):
        from kernel import assistant, signals

        p = self.new(title="Equipment loans")
        signals.receive(self.factory, "The loans list should say who has each drill", channel="chat",
                        source="Teams channel", person="Aino")
        signals.receive(self.factory, "Someone else's wish for the loans list", channel="chat", source="Teams channel",
                        person="Ben")
        feedback_loop.report(self.factory, words="Health lists failures without meaning", person="Aino",
                             persona="business_owner")
        for pid in (p.pid, None):
            out = assistant.ask(self.factory, "What happened to my report?", persona="developer", project_id=pid,
                                person="Aino")
            self.assertIn("S-001", out["answer"], pid)
            self.assertIn("waiting for its triage", out["answer"], pid)
            self.assertNotIn("S-002", out["answer"], pid)
            self.assertIn("my Rihmasto feedback", out["answer"], pid)
            routes = [x["args"].get("route") for x in out["propose"] if x.get("action") == "open"]
            self.assertTrue(routes and routes[0] == "#/square?trace=S-001", (pid, out["propose"]))
            self.assertEqual(out["navigate"]["route"], "#/square?trace=S-001", pid)   # the need's own trace
        signals.receive(self.factory, "A second report about the drills", channel="chat", source="Teams channel",
                        person="Aino")
        two = assistant.ask(self.factory, "what happened to my reports?", persona="developer", person="Aino")
        self.assertIn("S-001", two["answer"])
        self.assertIn("S-003", two["answer"])
        routes = [x["args"].get("route") for x in two["propose"] if x.get("action") == "open"]
        self.assertEqual(routes, ["#/square?trace=S-001", "#/square?trace=S-003"])
        static = REPO_ROOT / "cockpit" / "static"                   # the Square lists and focuses a traced need
        screens = (static / "screens.js").read_text(encoding="utf-8")
        self.assertIn("focusHeld(main, held)", screens)
        self.assertIn("const shown = [...SQ_SHOWN, ...(held", screens)
        self.assertIn("!/^S-\\d+$/.test(q.trace)", (static / "square_signals.js").read_text(encoding="utf-8"))
        own = assistant.ask(self.factory, "what happened to my Rihmasto feedback?", persona="developer",
                            person="Aino")
        self.assertIn("FB-0001", own["answer"])
        nobody = assistant.ask(self.factory, "What happened to my report?", persona="developer", person="Cara")
        self.assertIn("FB-0001", nobody["answer"])                  # no reports on the Square: as before

    def test_FR_FBL1_AC_6_my_feedback_is_rihmastos_feedback_list_though_the_person_has_square_reports(self):
        from kernel import assistant, signals

        p = self.new(title="Equipment loans")
        signals.receive(self.factory, "The loans list should say who has each drill", channel="chat",
                        source="Teams channel", person="Aino")
        feedback_loop.report(self.factory, words="Health lists failures without meaning", person="Aino",
                             persona="business_owner")
        for pid in (p.pid, None):
            for view in (None, "feedback"):
                for question in ("what happened to my feedback?", "is my feedback fixed?", "feedback loop",
                                 "what happened to my feedback reports?"):
                    out = assistant.ask(self.factory, question, persona="developer", project_id=pid, view=view,
                                        person="Aino")
                    self.assertIn("FB-0001", out["answer"], (question, pid, view))
                    self.assertNotIn("S-001", out["answer"], (question, pid, view))
                    self.assertEqual(out["navigate"]["route"], "#/feedback", (question, pid, view))
            here = assistant.ask(self.factory, "what happened to my report?", persona="developer", project_id=pid,
                                 view="feedback", person="Aino")           # asked on Your feedback: that list
            self.assertIn("FB-0001", here["answer"], pid)
            self.assertNotIn("S-001", here["answer"], pid)
            bugs = assistant.ask(self.factory, "did anyone fix my bugs?", persona="developer", project_id=pid,
                                 person="Aino")
            self.assertIn("S-001", bugs["answer"], pid)                    # reports and bugs: the Square first
        gone = feedback_loop_chat.answer(self.factory, "FB-0042 is fixed in abc1234", None, "developer",
                                         person="Aino")
        self.assertIn("what happened to my feedback?", gone["answer"])   # its own hint leads to the FB list

    def test_FR_FBL1_AC_6_a_report_collected_on_the_open_project_is_traced_with_its_take_me_there(self):
        from kernel import assistant
        from kernel.change import submit

        p = self.new(title="Equipment loans")
        card = submit(p, persona="end_user", person="Cara", text="The return date is not saved")
        submit(p, persona="end_user", person="Ben", text="Someone else's report")
        out = assistant.ask(self.factory, "What happened to my report?", persona="developer", project_id=p.pid,
                            person="Cara")
        self.assertIn(card["id"], out["answer"])
        self.assertIn("The return date is not saved", out["answer"])
        self.assertNotIn("Someone else's report", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/square?project={p.pid}&trace=tryit:{card['id']}")
        self.assertIn("my Rihmasto feedback", out["answer"])
        elsewhere = assistant.ask(self.factory, "What happened to my report?", persona="developer", person="Cara")
        self.assertNotIn(card["id"], elsewhere["answer"])           # a project's records are read in that project


class PersonMovesTest(FactoryTestCase):
    """A person moves an item on in Ask Rihma, as the MCP tool does: take it, fix it, confirm it, won't fix."""

    def setUp(self) -> None:
        from unittest import mock

        super().setUp()
        # the moves are said in words here, never read from this checkout's own history: a commit of Rihmasto that
        # names FB-0003 (the owner's item of that id) must not make the test's FB-0003 read fixed
        patcher = mock.patch("kernel.feedback_commits.named", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        for words in ("The map shows nothing", "Health says nothing useful", "The board is empty"):
            feedback_loop.report(self.factory, words=words, person="Aino", persona="business_owner")

    def ask(self, question: str) -> dict:
        return feedback_loop_chat.answer(self.factory, question, None, "developer", person="Aino")

    def test_FR_FBL1_AC_7_ask_rihma_proposes_take_fixed_confirm_and_wont_fix_on_the_items_route(self):
        from unittest import mock

        from cockpit import server

        cases = (("I'll take FB-0001", "FB-0001", {"state": "being fixed"}),
                 ("FB-0002 is fixed in abc1234", "FB-0002", {"state": "fixed", "commit": "abc1234"}),
                 ("mark FB-0001 fixed in commit 0123abcd", "FB-0001", {"state": "fixed", "commit": "0123abcd"}),
                 ("won't fix FB-0003: covered by FB-0002", "FB-0003", {"state": "won't fix",
                                                                      "note": "covered by FB-0002"}))
        for question, fid, want in cases:
            got = self.ask(question)
            self.assertIsNotNone(got, question)
            args = got["propose"][0]["args"]
            self.assertEqual(args["op"], "update_feedback", question)
            self.assertEqual({k: args.get(k) for k in want}, want, question)
            self.assertEqual((args["call"]["method"], args["call"]["path"]), ("POST", f"/api/feedback/loop/{fid}"))
            self.assertEqual(server._route("POST", args["call"]["path"])[1], "post_feedback_loop_item")
        vague = self.ask("close FB-0003")
        self.assertEqual(vague["propose"], [])
        self.assertIn("commit", vague["answer"])
        self.assertIn("why", vague["answer"])
        named = {"FB-0002": [{"commit": "f" * 40, "at": "2026-11-23T10:00:00+00:00", "subject": "Health explains"}]}
        with mock.patch("kernel.feedback_commits.named", return_value=named):
            confirm = self.ask("confirm FB-0002")
        args = confirm["propose"][0]["args"]
        self.assertEqual((args["state"], args["commit"]), ("fixed", "f" * 40))
        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="Aino", persona="developer",
                             commit=args["commit"], summary=args.get("summary", ""))
        with mock.patch("kernel.feedback_commits.named", return_value=named):
            row = next(r for r in feedback_loop.items(self.factory) if r["id"] == "FB-0002")
        self.assertNotEqual(row["fix"].get("confirmed"), False)           # a person confirmed it
        self.assertIsNone(self.ask("FB-0009 is fixed in abc1234")["propose"] or None)
        feedback_loop.update(self.factory, "FB-0002", state="being fixed", by="Aino", persona="developer")
        for not_a_move in ("take me to FB-0001", "is FB-0001 fixed?", "feedback: FB-0001 is fixed but the map is not",
                           "FB-0002 is not fixed", "FB-0002 fixed?", "can you confirm FB-0002 is fixed?",
                           "tell me whether FB-0002 is fixed", "FB-0002 is still not fixed after abc1234",
                           "Could you check if FB-0001 is fixed in abc1234?", "Are you working on FB-0001",
                           "FB-0002 isn't fixed", "FB-0002 is still broken", "nobody is working on FB-0001",
                           "would you take FB-0001", "will FB-0003 be fixed", "should I take FB-0001",
                           "I am not working on FB-0001", "FB-0002 was never fixed in abc1234"):
            got = self.ask(not_a_move)
            moves = [x for x in (got or {}).get("propose", []) if x.get("args", {}).get("op") == "update_feedback"]
            self.assertEqual(moves, [], not_a_move)

    def test_FR_FBL1_AC_7_the_your_feedback_page_has_the_signed_moves(self):
        js = (REPO_ROOT / "cockpit" / "static" / "feedback_loop.js").read_text(encoding="utf-8")
        import json

        from kernel import parity

        on_map = {c["id"]: c for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        for control in ("fbl_take", "fbl_fixed", "fbl_confirm", "fbl_wont"):
            self.assertIn(f'"data-control": "{control}"', js)
            self.assertIn(control, on_map)                                   # the assistant map points at it
            self.assertTrue(on_map[control]["where"] and on_map[control]["does"] and on_map[control]["synonyms"])
            self.assertEqual(parity.CHAT[control], ("op", "update_feedback"), control)   # and Ask does the same
        self.assertIn("/api/feedback/loop/", js)
        self.assertIn("signed()", js)


class PersonMovesRouteTest(CockpitTestCase):
    """The move Ask Rihma proposes, confirmed on the cockpit's own route, signed by the person."""

    def test_FR_FBL1_AC_7_a_confirmed_move_lands_on_the_items_route_in_the_persons_name(self):
        feedback_loop.report(self.factory, words="The map shows nothing", person="Aino", persona="business_owner")
        signer = {"person": "Aino", "persona": "developer"}
        for question, state in (("I'll take FB-0001", "being fixed"), ("FB-0001 is fixed in abc1234", "fixed")):
            call = feedback_loop_chat.answer(self.factory, question, None, "developer",
                                             person="Aino")["propose"][0]["args"]["call"]
            status, out, _ = self.call(call["method"], call["path"], {**call.get("body", {}), **signer})
            self.assertEqual(status, 200, out)
            row = next(r for r in feedback_loop.items(self.factory) if r["id"] == "FB-0001")
            self.assertEqual((row["state"], row["history"][-1]["by"]), (state, "Aino"))
        self.assertEqual(row["fix"]["commit"], "abc1234")
        status, _, _ = self.call("POST", "/api/feedback/loop/FB-0001", {"state": "won't fix", **signer})
        self.assertEqual(status, 400)                                     # won't fix without why is refused


def git(repo, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                           "commit.gpgsign=false", *args], cwd=repo, capture_output=True, text=True,
                          check=True).stdout.strip()


class RunningTest(FactoryTestCase):
    """A fix is running here only when it is in the commit this cockpit started on, not merely on disk."""

    def test_FR_FBL1_AC_1_a_fix_committed_after_start_is_on_disk_not_running_until_the_cockpit_restarts(self):
        from unittest import mock

        from kernel import govern_trace

        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "a.txt").write_text("one", encoding="utf-8")
        git(repo, "add", "a.txt")
        git(repo, "commit", "-q", "-m", "start")
        started = git(repo, "rev-parse", "HEAD")
        (repo / "a.txt").write_text("two", encoding="utf-8")
        git(repo, "commit", "-q", "-am", "the fix, committed while the cockpit runs")
        fix = git(repo, "rev-parse", "HEAD")
        with mock.patch.object(feedback_loop, "REPO_ROOT", repo), \
                mock.patch.object(feedback_loop, "STARTED", started, create=True):
            self.assertIs(feedback_loop.live_here(started), True)
            self.assertEqual(feedback_loop.live_here(fix), feedback_loop.ON_DISK)
            row = {"id": "FB-0001", "words": "x", "state": "fixed", "live": feedback_loop.live_here(fix),
                   "fix": {"commit": fix, "summary": "fixed it"}}
            self.assertIn("on disk, not running yet: restart the cockpit", feedback_loop.said(row))
            self.assertEqual(govern_trace._running_here(fix)["state"], "look")
            self.assertIn("restart", govern_trace._running_here(fix)["said"])
        with mock.patch.object(feedback_loop, "REPO_ROOT", repo), \
                mock.patch.object(feedback_loop, "STARTED", fix, create=True):     # restarted on the fix
            self.assertIs(feedback_loop.live_here(fix), True)
        with mock.patch.object(feedback_loop, "REPO_ROOT", repo), \
                mock.patch.object(feedback_loop, "STARTED", None, create=True):    # not a git checkout at start
            self.assertIsNone(feedback_loop.live_here(fix))

    def test_FR_FBL1_AC_1_the_cockpit_reads_the_commit_it_started_on_when_it_starts(self):
        out = subprocess.run([sys.executable, "-c", "import sys, cockpit.server; "
                              "print(sys.modules['kernel.feedback_loop'].STARTED)"], cwd=REPO_ROOT,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        from kernel.kept_answers import head as on_disk

        self.assertEqual(out.stdout.strip(), str(on_disk(REPO_ROOT)))


if __name__ == "__main__":
    unittest.main()
