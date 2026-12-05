"""FR-XBD1: keeping a board kept outside git in step, with a person in the loop.

A fake gh (kernel/board_sync_github.py ``RUNNER``) and a fake HTTP call (kernel/board_sync_rest.py ``HTTP``) stand in
for GitHub, Jira and Linear: nothing reaches a network and no real token exists. The project's own work is a kept
scan with three cards (tests/board_fakes.py).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import board_link, board_sync, board_sync_chat, board_sync_github, board_sync_rest  # noqa: E402
from kernel import progress as kprogress  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

DEV = {"person": "Dana Example", "persona": "developer"}
REPO = "studio-example/lantern"
MAP = {"doing": "in_progress", "review": "review"}
ISSUES = [{"number": 1, "title": "GAME-1 Hero walk cycle", "state": "OPEN", "labels": [], "assignees": [],
           "url": "https://github.com/studio-example/lantern/issues/1"},
          {"number": 2, "title": "GAME-2 Jump sound", "state": "OPEN", "labels": [{"name": "doing"}],
           "assignees": [{"login": "sam"}], "url": "https://github.com/studio-example/lantern/issues/2"},
          {"number": 4, "title": "Only on the board", "state": "CLOSED", "labels": [], "assignees": []}]
TOKEN = "fake-token-value-0000"


def cards():
    return [bf.card("own-1", "GAME-1", "Hero walk cycle", "done"),
            bf.card("own-2", "GAME-2", "Jump sound", "review"),
            bf.card("own-3", "GAME-3", "Save slots", "backlog")]


class FakeGh:
    """gh as this test needs it: the issue list, and every write recorded; ``fail`` names a write that fails."""

    def __init__(self, fail: str = "", down: bool = False):
        self.calls: list[list[str]] = []
        self.fail, self.down = fail, down

    def __call__(self, argv: list[str]) -> tuple[int, str]:
        self.calls.append(argv)
        if self.down:
            return 1, "gh: not logged in"
        if argv[1:3] == ["issue", "list"]:
            return 0, json.dumps(ISSUES)
        if self.fail and self.fail in " ".join(argv):
            return 1, "HTTP 403: Resource not accessible"
        if argv[1:3] == ["issue", "create"]:
            return 0, "https://github.com/studio-example/lantern/issues/9"
        return 0, ""

    def writes(self) -> list[str]:
        return [" ".join(a[1:3] + ([a[-1]] if "--" in a else a[3:4])) for a in self.calls
                if a[1:3] != ["issue", "list"]]


class FakeHttp:
    """Jira and Linear as this test needs them; the headers each call carried are kept."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict[str, str], bytes | None]] = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        if "/rest/api/2/search" in url:
            return 200, json.dumps({"issues": [{"key": "GAME-2", "fields": {
                "summary": "Jump sound", "status": {"name": "In Progress"}, "assignee": {"displayName": "Sam"}}}]})
        if url.endswith("/transitions") and method == "GET":
            return 200, json.dumps({"transitions": [{"id": "31", "to": {"name": "Review"}}]})
        if url.endswith("/transitions"):
            return 204, ""
        if "linear.app" in url:
            return 200, json.dumps({"data": {"teams": {"nodes": [{"id": "t1", "states": {"nodes": [
                {"id": "s1", "name": "Todo"}, {"id": "s2", "name": "In Review"}]}, "issues": {"nodes": [
                    {"id": "L1", "identifier": "GAME-1", "title": "Hero walk cycle", "state": {"name": "Todo"},
                     "url": "https://linear.app/studio/issue/GAME-1"}]}}]}}})
        return 401, f"bad token {headers.get('Authorization')}"


class SyncCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        bf.scan_doc(self.p, cards())
        self.gh = FakeGh()
        self.enterContext(mock.patch.dict(board_sync_github.RUNNER, {"gh": self.gh}))
        self.http = FakeHttp()
        self.enterContext(mock.patch.dict(board_sync_rest.HTTP, {"call": self.http}))

    def link(self, **fields):
        return board_link.set_link(self.p, {"kind": "github_issues", "address": REPO, "status_map": MAP, **fields},
                                   **DEV)


class ReadTest(SyncCase):
    def test_FR_XBD1_AC_2_gh_reads_the_issues_with_their_own_words(self):
        self.link()
        got = board_sync.read(self.p)
        by = {i["code"]: i for i in got["items"]}
        self.assertEqual((by["#1"]["status"], by["#1"]["column"]), ("open", "backlog"))
        self.assertEqual((by["#2"]["status"], by["#2"]["column"], by["#2"]["owner"]), ("doing", "in_progress", "sam"))
        self.assertEqual(by["#4"]["column"], "done")
        self.assertEqual(self.gh.calls[0][:3], ["gh", "issue", "list"])

    def test_FR_XBD1_AC_2_a_board_that_cannot_be_read_says_why_never_zero_items(self):
        self.link()
        self.gh.down = True
        got = board_sync.read(self.p)
        self.assertIsNone(got["items"])
        self.assertTrue(got["why"].startswith("not read: gh could not list"), got["why"])
        out = board_sync.pull(self.p, **DEV)
        self.assertEqual((out["pulled"]["count"], out["plan"]["in_step"]), (None, None))
        rec = self.p.ledger().of_kind("external_board_pulled")[-1]["event"]["payload"]
        self.assertIn("not logged in", rec["why"])

    def test_FR_XBD1_AC_2_jira_and_linear_read_with_a_token_named_and_read_at_call_time(self):
        board_link.set_link(self.p, {"kind": "jira", "address": "https://studio.example.net/browse/GAME",
                                     "token_env": "STUDIO_JIRA"}, **DEV)
        self.assertIn("no token", board_sync.read(self.p)["why"])
        with mock.patch.dict(os.environ, {"STUDIO_JIRA": TOKEN}):
            got = board_sync.read(self.p)
        self.assertEqual((got["items"][0]["code"], got["items"][0]["column"]), ("GAME-2", "in_progress"))
        self.assertEqual(self.http.calls[-1][2]["Authorization"], "Bearer " + TOKEN)
        board_link.set_link(self.p, {"kind": "linear", "address": "https://linear.app/studio/team/GAME",
                                     "token_env": "STUDIO_LINEAR"}, **DEV)
        with mock.patch.dict(os.environ, {"STUDIO_LINEAR": TOKEN}):
            got = board_sync.pull(self.p, **DEV)
        self.assertEqual(got["pulled"]["count"], 1)
        kept = json.dumps([self.p.read(board_link.FILE), self.p.read("board_sync.json"),
                           [r["event"] for r in self.p.ledger().records()]])
        self.assertNotIn(TOKEN, kept)

    def test_FR_XBD1_AC_2_a_refused_token_is_never_echoed(self):
        board_link.set_link(self.p, {"kind": "jira", "address": "https://other.example.net/browse/GAME",
                                     "token_env": "STUDIO_JIRA"}, **DEV)
        self.http.calls.clear()
        with mock.patch.dict(board_sync_rest.HTTP, {"call": lambda m, u, h, b: (401, "bad " + TOKEN)}), \
                mock.patch.dict(os.environ, {"STUDIO_JIRA": TOKEN}):
            got = board_sync.read(self.p)
        self.assertNotIn(TOKEN, got["why"])
        self.assertIn("***", got["why"])


class ApplyTest(SyncCase):
    def planned(self):
        self.link()
        board_sync.pull(self.p, **DEV)
        return board_sync.plan(self.p)

    def test_FR_XBD1_AC_3_the_plan_matches_by_code_and_ticks_the_pushes(self):
        plan = self.planned()
        kinds = {(d["kind"], d.get("code")) for d in plan["deltas"]}
        self.assertIn(("push", "GAME-1"), kinds)                       # ours Done, the issue open
        self.assertIn(("push", "GAME-2"), kinds)                       # ours Review, the issue doing
        self.assertIn(("create", "GAME-3"), kinds)
        self.assertIn("only_theirs", {d["kind"] for d in plan["deltas"]})
        self.assertEqual((plan["in_step"], plan["next"]), (False, "push"))

    def test_FR_XBD1_AC_4_a_signed_push_writes_each_change_and_one_refusal_never_stops_the_rest(self):
        plan = self.planned()
        self.gh.fail = "issue close --repo studio-example/lantern -- 1"
        ids = [d["id"] for d in plan["deltas"] if d["ticked"]]
        rep = kprogress.Reporter(board_sync.KIND, "Keeping the board in step")
        out = board_sync.apply(self.p, ids, progress=rep, **DEV)
        self.assertEqual((len(out["applied"]), len(out["refused"])), (2, 1))
        self.assertIn("HTTP 403", out["refused"][0]["why"])
        self.assertIn("issue edit 2", self.gh.writes())
        self.assertIn("issue create --repo", self.gh.writes())
        label = next(a for a in self.gh.calls if a[1:3] == ["issue", "edit"])
        self.assertEqual(label[5:], ["--add-label", "review", "--remove-label", "doing", "--", "2"])
        rec = self.p.ledger().of_kind("board_sync_applied")[-1]["event"]["payload"]
        self.assertEqual((rec["applied"], rec["refused"], rec["person"]), (2, 1, "Dana Example"))
        self.assertEqual(rep.since(0)["state"], "done")
        again = board_sync.plan(self.p)
        self.assertNotIn(("push", "GAME-2"), {(d["kind"], d.get("code")) for d in again["deltas"]})
        self.assertNotIn(("pull", "GAME-2"), {(d["kind"], d.get("code")) for d in again["deltas"]})
        self.assertNotIn(("create", "GAME-3"), {(d["kind"], d.get("code")) for d in again["deltas"]})

    def test_FR_XBD1_AC_4_plan_is_in_step_immediately_after_all_deltas_apply(self):
        plan = self.planned()
        ids = [d["id"] for d in plan["deltas"] if d["ticked"]]
        out = board_sync.apply(self.p, ids, **DEV)
        self.assertEqual((len(out["applied"]), len(out["refused"])), (3, 0))
        after = board_sync.plan(self.p)
        self.assertTrue(after["in_step"], after["deltas"])
        self.assertEqual(after["drift"], 0, after["deltas"])
        self.assertEqual([d for d in after["deltas"] if d["kind"] in ("push", "pull", "create")], [])
        st = board_sync.state(self.p)
        self.assertIn("9", st["synced"])
        self.assertEqual(st["mapping"]["9"], "own-3")

    def test_FR_XBD1_AC_4_closing_a_labelled_github_issue_removes_old_label_and_reads_as_done(self):
        bf.scan_doc(self.p, [bf.card("own-2", "GAME-2", "Jump sound", "done")])
        plan = self.planned()
        push = next(d for d in plan["deltas"] if d["kind"] == "push" and d.get("code") == "GAME-2")
        out = board_sync.apply(self.p, [push["id"]], **DEV)
        self.assertEqual(len(out["applied"]), 1)
        edit_calls = [a for a in self.gh.calls if a[1:3] == ["issue", "edit"]]
        self.assertEqual(edit_calls, [["gh", "issue", "edit", "--repo", REPO, "--remove-label", "doing", "--", "2"]])
        # Even if a closed issue still carries a non-done status label on GitHub, reading maps it to done
        closed_with_label = {"number": 2, "title": "GAME-2 Jump sound", "state": "CLOSED",
                             "labels": [{"name": "doing"}], "assignees": []}
        self.assertEqual(board_sync_github._issue_word(closed_with_label, MAP), "closed")

    def test_FR_XBD1_AC_4_a_push_is_refused_unsigned_on_a_pull_only_link_or_for_a_delta_not_in_the_plan(self):
        plan = self.planned()
        ids = [d["id"] for d in plan["deltas"] if d["ticked"]]
        with self.assertRaises(DecisionRefused):
            board_sync.apply(self.p, ids, person="agent", persona="developer")
        with self.assertRaises(ValueError):
            board_sync.apply(self.p, ["D-0000000000"], **DEV)
        self.link(direction="pull")
        with self.assertRaises(ValueError):
            board_sync.apply(self.p, ids, **DEV)
        self.assertEqual(self.gh.writes(), [])

    def test_FR_XBD1_AC_4_a_conflict_is_settled_by_a_person_keeping_ours_or_theirs(self):
        self.planned()
        st = board_sync.state(self.p)
        st["synced"] = {"2": {"ours": "in_progress", "theirs": "backlog"}}
        self.p.write(board_sync.STATE, st)
        conflict = next(d for d in board_sync.plan(self.p)["deltas"] if d["kind"] == "conflict")
        self.assertFalse(conflict["ticked"])
        out = board_sync.resolve(self.p, conflict["id"], "theirs", **DEV)
        self.assertNotIn("conflict", {d["kind"] for d in out["plan"]["deltas"]})
        self.assertEqual(self.p.ledger().of_kind("board_sync_resolved")[-1]["event"]["payload"]["keep"], "theirs")


class ChatTest(SyncCase):
    def test_FR_XBD1_AC_6_ask_rihma_links_reads_and_pushes_from_the_plan(self):
        out = board_sync_chat.answer(self.factory, f"link the board at https://github.com/{REPO}", self.p,
                                     "developer")
        body = out["propose"][0]["args"]["call"]["body"]
        self.assertEqual((body["kind"], body["address"]), ("github_issues", f"https://github.com/{REPO}"))
        self.link()
        out = board_sync_chat.answer(self.factory, "is the studio board in step?", self.p, "developer")
        self.assertIn("not read yet", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "pull_external_board")
        board_sync.pull(self.p, **DEV)
        out = ask(self.factory, "keep the studio board in step", persona="developer", project_id=self.p.pid,
                  model=None)
        self.assertIn("Not in step", out["answer"])
        prop = next(p for p in out["propose"] if p["args"]["op"] == "push_external_board")
        self.assertEqual(len(prop["args"]["call"]["body"]["deltas"]), 3)
        out = board_sync_chat.answer(self.factory, "keep the studio board in step", self.p, "stakeholder")
        self.assertEqual(out["propose"], [])
        self.assertIn("not a stakeholder", out["answer"])

    def test_FR_XBD1_AC_6_ask_rihma_does_not_steal_git_push_or_unrelated_board_phrases(self):
        for q in ("push my changes", "how do I push my changes to git?", "push the code changes",
                  "keep the board clean"):
            self.assertIsNone(board_sync_chat.answer(self.factory, q, self.p, "developer"), q)
            full = ask(self.factory, q, persona="developer", project_id=self.p.pid, model=None)
            self.assertNotIn("xb_link", full.get("matches") or [], q)
        self.link()
        board_sync.pull(self.p, **DEV)
        for q in ("push the board changes", "push changes to the studio board", "apply the board sync"):
            got = board_sync_chat.answer(self.factory, q, self.p, "developer")
            self.assertIsNotNone(got, q)
            self.assertEqual(got["navigate"]["control"], "xb_push", q)


class RouteTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        bf.scan_doc(self.p, cards())
        self.gh = FakeGh()
        self.enterContext(mock.patch.dict(board_sync_github.RUNNER, {"gh": self.gh}))
        self.base = f"/api/projects/{self.p.pid}/board"

    def settled(self):
        until = time.monotonic() + 30
        while time.monotonic() < until:
            rep = kprogress.live(kprogress.key_for(self.p, board_sync.KIND))
            if rep is None or rep.since(0)["state"] != "running":
                return rep
            time.sleep(0.05)
        self.fail("the push never ended")

    def test_FR_XBD1_AC_4_the_routes_link_read_and_push_as_a_job_with_live_progress(self):
        status, got, _ = self.call("GET", f"/api/projects/{self.p.pid}/external-board")
        self.assertEqual((status, got["plan"]["in_step"], got["plan"]["next"]), (200, None, "link"))
        status, got, _ = self.call("PUT", f"{self.base}/link", {"kind": "github_issues", "address": REPO,
                                                                "status_map": MAP, "person": "", "persona": "developer"})
        self.assertEqual(status, 403, got)
        status, got, _ = self.call("PUT", f"{self.base}/link", {"kind": "github_issues", "address": REPO,
                                                                "token_env": "ghp_valuenotname", **DEV})
        self.assertEqual(status, 400, got)
        status, got, _ = self.call("PUT", f"{self.base}/link", {"kind": "github_issues", "address": REPO,
                                                                "status_map": MAP, **DEV})
        self.assertEqual((status, got["linked"]), (200, True), got)
        status, got, _ = self.call("POST", f"{self.base}/sync/pull", DEV)
        self.assertEqual((status, got["pulled"]["count"]), (200, 3), got)
        ids = [d["id"] for d in got["plan"]["deltas"] if d["ticked"]]
        status, got, _ = self.call("POST", f"{self.base}/sync", {"deltas": ids, **DEV})
        self.assertEqual((status, got["started"]), (200, 3), got)
        rep = self.settled()
        self.assertEqual(rep.since(0)["state"], "done")
        status, got, _ = self.call("GET", f"{self.base}/sync")
        self.assertEqual(got["last_push"]["applied"], 3)
        kinds = [r["event"]["kind"] for r in self.p.ledger().records()]
        self.assertLess(kinds.index("board_sync_started"), kinds.index("board_sync_applied"))
        status, got, _ = self.call("POST", f"{self.base}/sync", {"deltas": ["D-0000000000"], **DEV})
        self.assertEqual(status, 400, got)


if __name__ == "__main__":
    import unittest

    unittest.main()
