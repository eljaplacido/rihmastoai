"""FR-OBD1-AC-1: commits, hosted issues and pull requests, and Rihma's proposals are cards on the organic board.

A git repository invented in a temp folder (tests/status_fakes.py) gets commits; a fake gh answers for a GitHub
repository named here; Rihma's ranked fixes are given. Nothing connects anywhere.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import board_more_cards, board_more_chat, organic_board, project_origin, project_scan, status_chat  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
SLUG = "example-org/bookings"
ISSUES = [{"number": 12, "title": "Export breaks on leap days", "labels": [], "assignees": [],
           "updatedAt": "2026-12-01T09:00:00Z", "url": "https://github.com/example-org/bookings/issues/12"},
          {"number": 14, "title": "Dark mode for reports", "labels": [{"name": "in-progress"}], "assignees": [],
           "updatedAt": "2026-12-01T10:00:00Z", "url": "https://github.com/example-org/bookings/issues/14"}]
PRS = [{"number": 15, "title": "Add the device token", "labels": [], "assignees": [{"login": "mira"}],
        "updatedAt": "2026-12-01T11:00:00Z", "url": "https://github.com/example-org/bookings/pull/15"}]
FIXES = [{"id": "status.scan:p", "title": "Scan the project again", "op": "scan_project", "critical": False,
          "writes": {}, "area": "status", "impact": "the Board is 9 days old", "priority": "P1"}]


def fake_gh(answers):
    calls = []

    def run(argv):
        calls.append(argv)
        return answers(argv)
    run.calls = calls
    return run


def signed_in(argv):
    return 0, json.dumps(PRS if argv[1] == "pr" else ISSUES)


class MoreCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.factory.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        project_origin.clear_cache()
        board_more_cards.clear_cache()
        self.addCleanup(board_more_cards.clear_cache)
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.p, self.main, self.run, self.home = sf.project(self.factory, root)
        for i, msg in enumerate(["S1-2: keep the device token", "Tidy the logging setup", "Fix the CI cache"]):
            (self.main / f"f{i}.txt").write_text(msg, encoding="utf-8")
            sf.git(self.main, "add", "-A")
            sf.git(self.main, *GIT_ID, "commit", "-q", "-m", msg)
        project_scan.scan(self.p, home=self.home, **DANA)
        self.gh = fake_gh(signed_in)
        self.enterContext(mock.patch.dict(board_more_cards.RUNNER, {"gh": self.gh}))
        self.enterContext(mock.patch("kernel.fixes_hub.suggest", return_value=FIXES))

    def hosted_on(self, slug=SLUG):
        why = None if slug else "its origin is a folder with no remote"
        return mock.patch("kernel.project_origin.github_repo", return_value={"slug": slug, "why": why})

    def cards(self, kind):
        return [c for c in organic_board.board(self.p)["cards"] if c["source"]["kind"] == kind]


class CommitTest(MoreCase):
    def test_FR_OBD1_AC_1_commits_are_done_cards_and_one_naming_a_code_is_attached_to_its_card(self):
        with self.hosted_on(None):
            commits = self.cards("commit")
            board = organic_board.board(self.p)
        titles = [c["title"] for c in commits]
        self.assertEqual(titles[:2], ["Fix the CI cache", "Tidy the logging setup"])    # newest first
        self.assertNotIn("S1-2: keep the device token", titles)
        c = commits[0]
        self.assertEqual((c["column"], len(c["code"]) >= 7, c["author"]), ("done", True, GIT_ID[1].split("=", 1)[1]))
        self.assertEqual(c["source"]["said"], board_more_cards.WORDS["commit"])
        s12 = next(x for x in board["cards"] if x.get("code") == "S1-2")
        self.assertEqual(s12["commits"][0]["subject"], "S1-2: keep the device token")
        self.assertEqual(s12["column"], "in_progress")                                  # its own word still rules
        self.assertLessEqual(len(commits), board_more_cards.COMMITS)

    def test_FR_OBD1_AC_1_commit_cards_are_capped_at_twenty(self):
        for i in range(25):
            (self.main / "many.txt").write_text(str(i), encoding="utf-8")
            sf.git(self.main, "add", "-A")
            sf.git(self.main, *GIT_ID, "commit", "-q", "-m", f"Step {i}")
        board_more_cards.clear_cache()
        with self.hosted_on(None):
            self.assertEqual(len(self.cards("commit")), board_more_cards.COMMITS)


class HostedTest(MoreCase):
    def test_FR_OBD1_AC_1_issues_go_to_backlog_or_in_progress_and_pull_requests_to_review(self):
        with self.hosted_on():
            issues = {c["code"]: c for c in self.cards("hosted_issue")}
            prs = self.cards("hosted_pr")
        self.assertEqual((issues["#12"]["column"], issues["#14"]["column"]), ("backlog", "in_progress"))
        self.assertEqual((prs[0]["code"], prs[0]["column"], prs[0]["owner"]), ("#15", "review", "mira"))
        self.assertEqual(prs[0]["url"], "https://github.com/example-org/bookings/pull/15")
        self.assertIn(["gh", "issue", "list", "--repo", SLUG, "--state", "open"], [a[:7] for a in self.gh.calls])

    def test_FR_OBD1_AC_1_hosted_cards_not_read_say_why_never_zero(self):
        missing = fake_gh(lambda argv: (127, "the GitHub command line (gh) is not installed on this computer"))
        with self.hosted_on(), mock.patch.dict(board_more_cards.RUNNER, {"gh": missing}):
            b = organic_board.board(self.p)
        self.assertFalse([c for c in b["cards"] if c["source"]["kind"].startswith("hosted")])
        self.assertIn("not installed", b["unread"][0]["why"])
        board_more_cards.clear_cache()
        out_of = fake_gh(lambda argv: (1, "You are not logged into any GitHub hosts."))
        with self.hosted_on(), mock.patch.dict(board_more_cards.RUNNER, {"gh": out_of}):
            b = organic_board.board(self.p)
        self.assertIn("gh auth login", b["unread"][0]["why"])
        with self.hosted_on(None):
            b = organic_board.board(self.p)
        self.assertEqual(b["unread"][0]["source"], "hosted")
        self.assertIn("no remote", b["unread"][0]["why"])
        said = status_chat.answer(self.factory, "what is on the board?", self.p, "developer")["answer"]
        self.assertIn("Not read (hosted)", said)


class ProposalTest(MoreCase):
    def test_FR_OBD1_AC_1_rihmas_proposals_are_suggested_backlog_cards_never_the_projects_own_work(self):
        with self.hosted_on(None):
            b = organic_board.board(self.p)
        props = [c for c in b["cards"] if c["source"]["kind"] == "rihma_proposal"]
        self.assertEqual(len(props), 1)
        p = props[0]
        self.assertEqual((p["column"], p["suggested"], p["fix"]["id"]), ("backlog", True, "status.scan:p"))
        self.assertIn("not the project's own work", p["source"]["said"])
        self.assertNotIn(p, project_scan.latest(self.p)["cards"])

    def test_FR_OBD1_AC_1_ask_rihma_names_the_sources_and_proposes_rihmas_fixes(self):
        with self.hosted_on():
            said = status_chat.answer(self.factory, "what is on the board?", self.p, "developer")["answer"]
            out = board_more_chat.answer(self.factory, "what does Rihma propose on the board?", self.p, "developer")
        self.assertIn("By source:", said)
        for word in ("commits", "hosted issues", "pull request", "Rihma proposal"):
            self.assertIn(word, said)
        self.assertIn("Scan the project again", out["answer"])
        args = out["propose"][0]["args"]
        self.assertEqual((args["op"], args["fixes"]), ("apply_fixes", ["status.scan:p"]))


if __name__ == "__main__":
    import unittest

    unittest.main()
