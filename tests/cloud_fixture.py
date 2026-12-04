"""Fixtures for cloud and remote agents' outputs (FR-CLD1, FR-CLD2): a working copy whose origin holds agents' commits
and an agent branch, and a fake gh that answers pull requests, runs, the sign-in and a comment.

``repos`` builds, in a temp folder, a bare "origin" and a working copy cloned from it. On main, in the window: a
person's own commit, one co-authored by Claude, one with a Claude session trailer, one by ``dependabot[bot]``; the
branch ``claude/fix-login`` (a person's commit, its only signal its prefix) is pushed to the origin and the working
copy fetched, so it is in ``refs/remotes/origin/*``. The working copy's origin then names a GitHub address (never
fetched again), so the project is "on GitHub" for gh. ``FakeGh`` stands in for gh_run's runner and records every
argv, stdin and environment it was given. Invented names only.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

SLUG = "owner/webshop"
WHEN = {"old": "2026-11-10T09:00:00+00:00", "person": "2026-11-22T06:00:00+00:00",
        "coauthor": "2026-11-22T07:00:00+00:00", "session": "2026-11-22T08:00:00+00:00",
        "bot": "2026-11-22T09:00:00+00:00", "branch": "2026-11-22T10:00:00+00:00"}
PERSON = ("Dana Example", "dana@example.org")


def git(root: Path, *args: str, when: str = WHEN["old"], who: tuple[str, str] = PERSON) -> str:
    env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_AUTHOR_NAME=who[0],
               GIT_AUTHOR_EMAIL=who[1], GIT_COMMITTER_NAME=who[0], GIT_COMMITTER_EMAIL=who[1],
               GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main", *args], cwd=root,
                          env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(root: Path, name: str, message: str, when: str, who: tuple[str, str] = PERSON) -> str:
    (root / name).write_bytes(f"{message}\n".encode())
    git(root, "add", "-A", when=when, who=who)
    git(root, "commit", "-q", "-m", message, when=when, who=who)
    return git(root, "rev-parse", "HEAD")


def repos(tmp: Path) -> dict[str, Any]:
    """The bare origin and the working copy, and the commits made (sha by name)."""
    bare, wc = tmp / "origin.git", tmp / "webshop"
    bare.mkdir(parents=True)
    git(bare, "init", "-q", "--bare")
    git(tmp, "clone", "-q", str(bare), str(wc))
    shas = {"old": commit(wc, "README.md", "Start the shop", WHEN["old"])}
    shas["person"] = commit(wc, "cart.py", "Tidy the cart", WHEN["person"])
    shas["coauthor"] = commit(wc, "login.py", "Fix the login timeout\n\nCo-Authored-By: Claude <noreply@example.com>",
                              WHEN["coauthor"])
    shas["session"] = commit(wc, "orders.py", "Add order export\n\nClaude-Session: "
                             "https://claude.ai/code/session_x", WHEN["session"])
    shas["bot"] = commit(wc, "deps.txt", "Bump urllib3 from 2.0 to 2.1", WHEN["bot"],
                         who=("dependabot[bot]", "bot@example.org"))
    git(wc, "push", "-q", "origin", "main")
    git(wc, "checkout", "-q", "-b", "claude/fix-login")
    shas["branch"] = commit(wc, "login_test.py", "Try a longer login timeout", WHEN["branch"])
    git(wc, "push", "-q", "origin", "claude/fix-login")
    git(wc, "checkout", "-q", "main")
    git(wc, "branch", "-q", "-D", "claude/fix-login")
    git(wc, "fetch", "-q", "origin")
    git(wc, "remote", "set-url", "origin", f"https://github.com/{SLUG}.git")
    return {"bare": bare, "wc": wc, "shas": shas}


def attach(project: Any, wc: Path) -> Any:
    project.update_meta(source_kind="attached", attached={"repo": str(wc)})
    return project


# -- a fake gh ------------------------------------------------------------------------------------------------------

def check(kind: str, value: str) -> dict[str, Any]:
    if kind == "run":
        return {"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": ""}
    if kind == "status":
        return {"__typename": "StatusContext", "state": value.upper()}
    return {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": value.upper()}


def pr(number: int, title: str, *, author: str, bot: bool = False, branch: str = "", draft: bool = False,
       state: str = "OPEN", review: str = "", checks: list[dict[str, Any]] | None = None,
       commits: list[dict[str, Any]] | None = None, body: str = "", labels: list[str] | None = None,
       updated: str = "2026-11-22T10:30:00Z", url: str | None = None,
       comments: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"number": number, "title": title, "state": state, "isDraft": draft,
            "author": {"login": author, "is_bot": bot}, "headRefName": branch or f"agent/pr-{number}",
            "headRefOid": "0" * 40, "baseRefName": "main", "createdAt": "2026-11-22T09:00:00Z", "updatedAt": updated,
            "mergedAt": "2026-11-22T10:00:00Z" if state == "MERGED" else None,
            "closedAt": None, "url": url or f"https://github.com/{SLUG}/pull/{number}",
            "labels": [{"name": x} for x in labels or []], "reviewDecision": review,
            "statusCheckRollup": checks or [], "commits": commits or [], "comments": comments or [], "body": body}


def pr_commit(oid: str, message: str, login: str = "dana-example", at: str = "2026-11-22T09:30:00Z") -> dict:
    return {"oid": oid, "messageHeadline": message.splitlines()[0], "messageBody": message, "committedDate": at,
            "authors": [{"login": login, "email": "someone@example.org", "name": "Someone"}]}


def four_prs(shas: dict[str, str]) -> list[dict[str, Any]]:
    """AC-2's four pull requests: a Copilot draft with checks running, a person's PR co-authored by Claude whose CI
    failed (holding the working copy's co-authored commit), a PR with a session link waiting for review, and one
    merged by a declared identity."""
    return [
        pr(11, "Add a search box", author="app/copilot-swe-agent", bot=True, branch="copilot/search", draft=True,
           checks=[check("run", "")]),
        pr(12, "Fix the login timeout", author="dana-example", branch="fix/login-timeout",
           checks=[check("done", "failure")],
           commits=[pr_commit(shas["coauthor"], "Fix the login timeout\n\nCo-Authored-By: Claude <x@example.com>")]),
        pr(14, "Export orders as CSV", author="dana-example", branch="feature/export", review="REVIEW_REQUIRED",
           checks=[check("done", "success"), check("done", "neutral"), check("status", "success")],
           body="Made in https://chatgpt.com/codex/tasks/task_e_1"),
        pr(15, "Nightly dependency refresh", author="nightly-bot", branch="nightly/refresh", state="MERGED",
           review="APPROVED"),
    ]


class FakeGh:
    """gh_run's runner: ``(argv, timeout, stdin, env) -> (code, stdout, stderr)``, answering from dicts."""

    def __init__(self, prs: list[dict[str, Any]] | None = None, runs: list[dict[str, Any]] | None = None, *,
                 signed_in: bool = True, missing: bool = False, hang: tuple[str, ...] = (), login: str = "dana-example"):
        self.prs, self.runs = prs or [], runs or []
        self.signed_in, self.missing, self.hang, self.login = signed_in, missing, hang, login
        self.calls: list[dict[str, Any]] = []
        self.comment_at = "2026-11-22T11:00:00Z"        # when a comment this fake takes is said to be made

    def __call__(self, argv: list[str], timeout: float, stdin: bytes | None, env: dict[str, str]):
        self.calls.append({"argv": list(argv), "stdin": stdin, "env": dict(env), "timeout": timeout})
        if self.missing:
            raise FileNotFoundError("gh")
        what = " ".join(argv[1:3])
        if what in self.hang:
            raise subprocess.TimeoutExpired(argv, timeout)
        if what == "auth status":
            return (0, b"", b"Logged in") if self.signed_in else (1, b"", b"You are not logged into any GitHub hosts")
        if not self.signed_in:
            return 4, b"", b"To get started with GitHub CLI, please run:  gh auth login"
        return self._answer(what, argv)

    def _comment(self, argv: list[str]) -> bytes:
        """``pr comment`` adds the signed-in person's comment to that pull request, as GitHub does."""
        number = int(argv[-1])
        for i, p in enumerate(self.prs):
            if p["number"] == number:
                said = {"author": {"login": self.login, "is_bot": False}, "createdAt": self.comment_at}
                self.prs[i] = dict(p, comments=[*p.get("comments", []), said])
        return f"https://github.com/{SLUG}/pull/{number}#issuecomment-1\n".encode()

    def _answer(self, what: str, argv: list[str]):
        if what == "pr list":
            return 0, json.dumps(self.prs).encode(), b""
        if what == "run list":
            return 0, json.dumps(self.runs).encode(), b""
        if what == "api user":
            return 0, (self.login + "\n").encode(), b""
        if what == "pr comment":
            return 0, self._comment(argv), b""
        return 1, b"", b"unknown command"

    def of(self, what: str) -> list[dict[str, Any]]:
        return [c for c in self.calls if " ".join(c["argv"][1:3]) == what]


__all__ = ["FakeGh", "PERSON", "SLUG", "WHEN", "attach", "check", "commit", "four_prs", "git", "pr", "pr_commit",
           "repos"]
