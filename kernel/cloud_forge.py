"""Agents' pull requests and CI runs on GitHub, read through the person's own gh sign-in (FR-CLD1).

Every gh call goes through kernel/gh_run.py: the environment's tokens removed (gh would otherwise act as a CI token's
account), no prompt, stdin closed for a read, a timeout and an output cap, the repository passed as the one argument
``--repo=owner/name``. Each argv is built from constants and checked values only: the date of ``--search`` is written
here from a parsed time, a pull request number is an int, the reply's words go through stdin.

A read is at most two calls: ``gh pr list`` (the window's pull requests with their commits, checks, review decision
and labels) and ``gh run list`` (scheduled runs a declared identity names, CI on agent branches). gh's answer is read
defensively and dropped: its JSON enums are upper case and lowered here; a check run's conclusion and a status
context's state both count; neutral and skipped never fail a pull request; a login has one form (``app/dependabot``
and ``dependabot[bot]`` are ``dependabot``); authors' emails are dropped; a body is read for session links, then
dropped; a pull request's address is always written here as ``https://github.com/<slug>/pull/<n>`` (an address from the
answer never reaches a link). What cannot be read is not measured with its reason and fix: gh missing, signed out,
slow, an answer too large, an origin that is not GitHub (GitLab, Bitbucket and Azure DevOps merge requests are not read yet).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from typing import Any

from kernel import cloud_rules, gh_run, project_origin, reach
from kernel.checks import ci as ci_check
from kernel.incidents import mask_text
from kernel.local_agents import _clean_text

TIMEOUT = gh_run.TIMEOUT
MAX_PRS = 40
MAX_RUNS = 50
PR_FIELDS = ("number,title,state,isDraft,author,headRefName,headRefOid,baseRefName,createdAt,updatedAt,mergedAt,"
             "closedAt,url,labels,reviewDecision,statusCheckRollup,commits,comments,body")
RUN_FIELDS = "databaseId,name,workflowName,event,status,conclusion,headBranch,headSha,createdAt,url"
BRANCH = re.compile(r"(?![-.])[A-Za-z0-9._/-]{1,200}\Z")
OTHER_FORGES = {"gitlab": "GitLab", "bitbucket": "Bitbucket", "azure_devops": "Azure DevOps"}
NO_TOOL_FIX = ["Install the GitHub CLI (gh) on this computer (cli.github.com)",
               "Then sign in with gh auth login, and use Test connection: GitHub"]
REVIEW = {"approved": "approved", "changes_requested": "changes_requested", "review_required": "required"}
_LOGIN_KEPT: dict[str, tuple[float, str | None]] = {}
LOGIN_S = 600


def _not(why: str, *, slug: str | None = None, verdict: str | None = None, fix: list[str] | None = None,
         cannot: list[str] | None = None) -> dict[str, Any]:
    return {"measured": False, "source": "gh pr list", "slug": slug, "outputs": [], "runs": [], "why": why,
            "fix": fix or [], "verdict": verdict, "cannot_see": cannot or []}


def slug_of(project: Any) -> tuple[str | None, str | None]:
    """(owner/name, None) for a project on GitHub, else (None, why not: the forge's words)."""
    org = project_origin.origin(project)
    kind = org.get("kind")
    if kind in OTHER_FORGES:
        return None, (f"its origin is on {OTHER_FORGES[kind]}: merge requests are not read for {OTHER_FORGES[kind]} "
                      "yet, commits and branches are read from git")
    if kind != "github":
        return None, "its origin is not a code host with pull requests; branches and commits are read from git"
    slug = str(org.get("slug") or "")
    try:
        gh_run.repo_arg(slug)
    except gh_run.GhRefused:
        return None, "its GitHub repository name is not a plain owner/name, so it was not read"
    return slug, None


def signed_in() -> str:
    """``ok``, ``gh_signed_out``, ``no_tool`` or ``timeout``: gh's own sign-in on this computer."""
    got = gh_run.run(["auth", "status"], timeout=reach.TIMEOUT)
    if got["verdict"] in ("no_tool", "timeout"):
        return got["verdict"]
    return "ok" if got["code"] == 0 else "gh_signed_out"


def _failed(got: dict[str, Any], slug: str) -> dict[str, Any]:
    """Why a gh read was not measured, with its fix."""
    verdict = got["verdict"]
    if verdict == "no_tool":
        return _not("the GitHub command line (gh) is not installed on this computer", slug=slug, verdict="no_tool",
                    fix=NO_TOOL_FIX)
    if verdict == "timeout":
        return _not(f"GitHub did not answer in {TIMEOUT} s", slug=slug, verdict="timeout",
                    fix=["Read again later", "Or use Test connection: GitHub"])
    if verdict == "too_large":
        return _not("the answer was too large: narrow the window", slug=slug, verdict="too_large")
    status = signed_in()
    if status == "gh_signed_out":
        return _not("GitHub is not signed in on this computer (the gh command line)", slug=slug,
                    verdict="gh_signed_out", fix=[*reach.fix("gh_signed_out"), "Then use Test connection: GitHub"])
    lines = (got.get("err") or "").strip().splitlines()
    last = mask_text(lines[-1], 200) if lines else ""
    return _not(f"GitHub refused the read{': ' + last if last else ''}", slug=slug, verdict="unknown",
                fix=["Use Test connection: GitHub"])


# -- parsing ----------------------------------------------------------------------------------------------------

def _check_words(c: dict[str, Any]) -> tuple[str, str, str]:
    return (str(c.get("conclusion") or "").lower(), str(c.get("status") or "").lower(),
            str(c.get("state") or "").lower())


def _ci(rollup: Any) -> str:
    """One word for a pull request's checks: failed, running, passed or none."""
    checks = [_check_words(c) for c in rollup if isinstance(c, dict)] if isinstance(rollup, list) else []
    if not checks:
        return "none"
    if any(con in ci_check.FAIL or st in ("failure", "error") for con, _, st in checks):
        return "failed"
    if any(status not in ("", "completed") or st in ("pending", "expected") for _, status, st in checks):
        return "running"
    return "passed"


def _who(raw: Any) -> tuple[str, bool]:
    a = raw if isinstance(raw, dict) else {}
    name = str(a.get("login") or "")
    return cloud_rules.login(name), bool(a.get("is_bot")) or name.lower().startswith("app/") or name.endswith("[bot]")


def _commits(raw: Any) -> tuple[list[str], list[str], str, str | None]:
    """(sha12s, author logins, their messages, the newest commit's time); emails are never read out."""
    shas, logins, texts, last = [], [], [], None
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            continue
        oid = str(c.get("oid") or "")
        if re.fullmatch(r"[0-9a-f]{40}", oid):
            shas.append(oid[:12])
        logins += [str(a.get("login")) for a in c.get("authors") or [] if isinstance(a, dict) and a.get("login")]
        texts.append(str(c.get("messageBody") or "")[:4096])
        at = str(c.get("committedDate") or c.get("authoredDate") or "")
        last = max(last or at, at) if at else last
    return shas, logins, "\n".join(texts), last


def _last_comment(raw: Any) -> dict[str, Any] | None:
    rows = [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []
    if not rows:
        return None
    who, bot = _who(rows[-1].get("author"))
    return {"author_login": who, "is_bot": bot, "at": rows[-1].get("createdAt")}


def _state(raw: dict[str, Any]) -> str:
    state = str(raw.get("state") or "").lower()
    return state if state in ("open", "closed", "merged") else "open"


def _plain(raw: Any) -> tuple[int, str] | None:
    """A pull request's number and branch when both are plain (they could reach a command line later)."""
    if not isinstance(raw, dict):
        return None
    number, branch = raw.get("number"), str(raw.get("headRefName") or "")
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= 9_999_999:
        return None
    return (number, branch) if BRANCH.match(branch) else None


def pull(raw: Any, slug: str) -> dict[str, Any] | None:
    """One pull request as an output, or None when a value that could reach a command line is not plain."""
    plain = _plain(raw)
    if plain is None:
        return None
    number, branch = plain
    author, bot = _who(raw.get("author"))
    shas, logins, texts, last = _commits(raw.get("commits"))
    labels = [str(x.get("name")) for x in raw.get("labels") or [] if isinstance(x, dict) and x.get("name")]
    ev = cloud_rules.evidence(logins=[str((raw.get("author") or {}).get("login") or ""), *logins],
                              text=str(raw.get("body") or "")[:8192] + "\n" + texts, labels=labels, branch=branch,
                              is_bot=bot)
    review = REVIEW.get(str(raw.get("reviewDecision") or "").lower(), "none")
    return {"id": f"pr-{number}", "kind": "pr", "number": number,
            "title": _clean_text(raw.get("title")) or f"Pull request #{number}", "branch": branch,
            "base": _clean_text(raw.get("baseRefName"), 200), "url": f"https://github.com/{slug}/pull/{number}",
            "opened_by": author, "opened_by_bot": bot, "draft": bool(raw.get("isDraft")), "state": _state(raw),
            "ci": _ci(raw.get("statusCheckRollup")), "review": review,
            "commits": shas, "last_commit_at": last, "last_comment": _last_comment(raw.get("comments")),
            "labels": labels[:12], "created_at": raw.get("createdAt"), "updated_at": raw.get("updatedAt"),
            "merged_at": raw.get("mergedAt"), "closed_at": raw.get("closedAt"), "at": raw.get("updatedAt"),
            "evidence": ev}


def run_of(raw: Any, slug: str) -> dict[str, Any] | None:
    """One workflow run, or None when its id or branch is not plain."""
    if not isinstance(raw, dict):
        return None
    rid, branch = raw.get("databaseId"), str(raw.get("headBranch") or "")
    if (isinstance(rid, bool) or not isinstance(rid, int) or not 0 < rid < 10**15
            or (branch and not BRANCH.match(branch))):
        return None
    workflow = _clean_text(raw.get("workflowName") or raw.get("name"), 80) or "a workflow"
    return {"id": f"run-{rid}", "kind": "run", "number": None, "title": workflow, "workflow": workflow,
            "branch": branch, "event": str(raw.get("event") or "").lower(),
            "status": str(raw.get("status") or "").lower(),
            "conclusion": str(raw.get("conclusion") or "").lower(), "at": raw.get("createdAt"),
            "url": f"https://github.com/{slug}/actions/runs/{rid}",
            "evidence": cloud_rules.evidence(workflow=workflow, branch=branch)}


def _rows(out: str) -> list[Any] | None:
    try:
        rows = json.loads(out or "[]")
    except ValueError:
        return None
    return rows if isinstance(rows, list) else None


def _search_date(since: str) -> str:
    at = dt.datetime.fromisoformat(str(since).replace("Z", "+00:00"))
    return "updated:>=" + (at if at.tzinfo else at.replace(tzinfo=dt.UTC)).astimezone(dt.UTC).strftime("%Y-%m-%d")


def _parsed(slug: str, rows: list[Any], run_rows: list[Any] | None) -> dict[str, Any]:
    prs = [pull(r, slug) for r in rows]
    runs = [run_of(r, slug) for r in run_rows or []]
    kept = [x for x in prs if x]
    kept_runs = [x for x in runs if x]
    bad = len(prs) - len(kept) + len(runs) - len(kept_runs)
    cannot = [f"{bad} answer(s) from GitHub not read: not plain values"] if bad else []
    if run_rows is None:
        cannot.append("GitHub's workflow runs were not read")
    return {"measured": True, "source": "gh pr list", "slug": slug, "outputs": kept, "runs": kept_runs, "why": None,
            "fix": [], "verdict": "ok", "cannot_see": cannot}


def read(project: Any, since: str) -> dict[str, Any]:
    """The window's pull requests and runs on GitHub, or not measured with why and the fix."""
    slug, why = slug_of(project)
    if slug is None:
        return _not(why or "not on GitHub")
    repo = gh_run.repo_arg(slug)
    got = gh_run.run(["pr", "list", repo, "--state", "all", "--limit", str(MAX_PRS), "--search", _search_date(since),
                      "--json", PR_FIELDS])
    if got["verdict"] != "ok":
        return _failed(got, slug)
    rows = _rows(got["out"])
    if rows is None:
        return _not("GitHub's answer could not be read", slug=slug, verdict="unknown")
    runs_got = gh_run.run(["run", "list", repo, "--limit", str(MAX_RUNS), "--json", RUN_FIELDS])
    return _parsed(slug, rows, _rows(runs_got["out"]) if runs_got["verdict"] == "ok" else None)


def account() -> str | None:
    """The GitHub account gh is signed in as on this computer (kept 10 minutes), for the reply's preview."""
    kept = _LOGIN_KEPT.get("login")
    if kept and time.monotonic() - kept[0] < LOGIN_S:
        return kept[1]
    got = gh_run.run(["api", "user", "--jq", ".login"])
    name = got["out"].strip() if got["verdict"] == "ok" else ""
    found = name if re.fullmatch(r"[A-Za-z0-9-]{1,39}", name) else None
    _LOGIN_KEPT["login"] = (time.monotonic(), found)
    return found


def comment(slug: str, number: int, text: str) -> dict[str, Any]:
    """Post the person's words as a comment on pull request ``number``, through stdin (never the command line)."""
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= 9_999_999:
        raise gh_run.GhRefused("a pull request number is a whole number")
    return gh_run.run(["pr", "comment", gh_run.repo_arg(slug), "--body-file", "-"], values=[str(number)],
                      stdin=text.encode("utf-8"))


def clear_cache() -> None:
    _LOGIN_KEPT.clear()


__all__ = ["MAX_PRS", "NO_TOOL_FIX", "TIMEOUT", "account", "clear_cache", "comment", "pull", "read", "run_of",
           "signed_in", "slug_of"]
