"""Agents' commits and branches from git refs already on this computer, for any code host (FR-CLD1).

Two sources, both read when present, never fetched here: Rihmasto's own mirror of the project (``repo.git``: its
``refs/remotes/origin/*`` after a read-only refresh of an origin elsewhere, and ``refs/remotes/upstream/*``, the
folder it was adopted from), and the project's working copy (``refs/remotes/*``, as of the person's own last fetch).
A cloud agent's branch that was never checked out here is found in those remote refs.

Per source: one ``for-each-ref`` over ``refs/remotes``, then one ``log`` of the default branch and one of every other
branch (past the default branch), each since a time formatted here from a parsed date, at most ``MAX_COMMITS``. Every
ref passed to git is a full refname read from ``for-each-ref`` that starts with ``refs/remotes/`` and holds only
plain characters; anything else is dropped and counted in what cannot be seen. Git runs with no prompt, no credential
helper, no optional locks and stdin closed, with a timeout: a source that does not answer is not measured, with the
reason. A commit's author email is never kept; its message is read for trailers and session links, then dropped.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import adopt_origin, cloud_rules, material_git, project_origin, wip
from kernel.local_agents import _clean_text

TIMEOUT = 20
MAX_COMMITS = 400
REF = re.compile(r"refs/remotes/(?P<remote>[A-Za-z0-9._-]{1,60})/(?P<branch>(?![-.])[A-Za-z0-9._/-]{1,200})\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
FORMAT = "%H%x1f%an%x1f%cI%x1f%S%x1f%s%x1f%B%x1e"
Git = Callable[..., tuple[int, str]]


def _git(cwd: Path | str, *args: str, timeout: float = TIMEOUT) -> tuple[int, str]:
    """A read-only git call: (exit code, output); 124 when it did not answer in time, 127 when git is missing."""
    try:
        proc = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=timeout, check=False,
                              env={**os.environ, **material_git._ENV})
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except OSError:
        return 127, "not installed"
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def since_arg(since: str) -> str:
    """``--since=<time>`` written by code from a parsed time, never from the words given."""
    at = dt.datetime.fromisoformat(str(since).replace("Z", "+00:00"))
    at = at if at.tzinfo else at.replace(tzinfo=dt.UTC)
    return "--since=" + at.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def plain_ref(name: str) -> re.Match[str] | None:
    """The refname's remote and branch when it is a plain ``refs/remotes/<remote>/<branch>``; else None."""
    m = REF.match(name)
    if m is None or ".." in name or "@{" in name or m.group("branch") == "HEAD" or name.endswith((".lock", "/")):
        return None
    return m


def _sources(project: Any) -> list[tuple[str, Path]]:
    found = []
    mirror = project.path("repo.git")
    if mirror.is_dir():
        found.append(("mirror", mirror))
    wc, _ = wip.working_copy(project)
    if wc is not None:
        found.append(("working copy", wc))
    return found


def _refs(folder: Path, git: Git, dropped: list[str]) -> tuple[dict[str, dict[str, Any]] | None, str | None]:
    """{refname: {branch, sha, at}} of the remote refs, or None and why git did not answer."""
    code, out = git(folder, "for-each-ref", "--format=%(refname)%1f%(objectname)%1f%(committerdate:iso-strict)",
                    "refs/remotes", timeout=TIMEOUT)
    if code != 0:
        return None, _why(code, out)
    refs: dict[str, dict[str, Any]] = {}
    for line in out.splitlines():
        name, _, rest = line.partition("\x1f")
        sha, _, at = rest.partition("\x1f")
        if name.endswith("/HEAD"):
            continue
        m = plain_ref(name)
        if m is None or not SHA.match(sha):
            dropped.append(name)
            continue
        refs[name] = {"branch": m.group("branch"), "sha": sha, "at": at or None}
    return refs, None


def _why(code: int, out: str) -> str:
    if code == 124:
        return f"git did not answer in {TIMEOUT} s"
    if code == 127:
        return "git is not installed on this computer"
    return "git could not read it"


def _commits(folder: Path, git: Git, refs: list[str], since: str, exclude: list[str]) -> tuple[list[dict], str | None]:
    if not refs:
        return [], None
    code, out = git(folder, "log", since_arg(since), f"--max-count={MAX_COMMITS}", "--source", f"--format={FORMAT}",
                    *refs, *[f"^{r}" for r in exclude], "--", timeout=TIMEOUT)
    if code != 0:
        return [], _why(code, out)
    rows = []
    for chunk in out.split("\x1e"):
        bits = chunk.strip("\n").split("\x1f")
        if len(bits) < 6 or not SHA.match(bits[0]):
            continue
        rows.append({"sha": bits[0], "author": bits[1], "at": bits[2], "source": bits[3], "subject": bits[4],
                     "body": bits[5][:4096]})
    return rows, None


def _commit(row: dict[str, Any], branch: str) -> dict[str, Any]:
    ev = cloud_rules.evidence(author_name=row["author"], text=row["body"], branch=branch,
                              is_bot=row["author"].lower().endswith("[bot]"))
    return {"id": f"commit-{row['sha'][:12]}", "kind": "commit", "sha": row["sha"], "sha12": row["sha"][:12],
            "branch": branch, "at": row["at"], "title": _clean_text(row["subject"]) or "(no subject)",
            "author_name": _clean_text(row["author"], 60), "evidence": ev}


def _default(project: Any, folder: Path, branches: set[str]) -> str | None:
    found = project_origin.branches(project, {"path": str(folder), "here": True, "kind": "git"})["default"]
    return found or next((b for b in ("main", "master", "trunk") if b in branches), None)


def _fresh(project: Any, kind: str, folder: Path) -> dict[str, Any]:
    if kind == "mirror":
        line = adopt_origin.said(project)
        if line is not None:
            return {"source": kind, "at": line.get("at"), "said": line["line"]}
        return {"source": kind, "at": None, "said": "Read from Rihmasto's copy of the folder it was adopted from."}
    head = folder / ".git" / "FETCH_HEAD"
    if head.is_file():
        at = dt.datetime.fromtimestamp(head.stat().st_mtime, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"source": kind, "at": at, "said": f"As of the last fetch in the working copy at "
                                                  f"{at[:16].replace('T', ' ')} UTC."}
    return {"source": kind, "at": None, "said": "The working copy was never fetched: what it holds is what was "
                                                 "cloned or pushed from here."}


def _one(project: Any, kind: str, folder: Path, since: str, git: Git, dropped: list[str]) -> dict[str, Any]:
    refs, why = _refs(folder, git, dropped)
    if refs is None:
        return {"kind": kind, "measured": False, "why": why}
    default = _default(project, folder, {r["branch"] for r in refs.values()})
    main = [n for n, r in refs.items() if r["branch"] == default]
    rest = [n for n in refs if n not in main]
    on_main, why_main = _commits(folder, git, main, since, [])
    others, why_rest = _commits(folder, git, rest, since, main)
    if why_main or why_rest:
        return {"kind": kind, "measured": False, "why": why_main or why_rest}
    commits = [_commit(r, default or "") for r in on_main]
    commits += [_commit(r, refs.get(r["source"], {}).get("branch", "")) for r in others]
    return {"kind": kind, "measured": True, "commits": commits, "heads": {refs[n]["branch"]: refs[n] for n in rest},
            "default": default, "fresh": _fresh(project, kind, folder)}


def _merged(ok: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    commits: dict[str, dict[str, Any]] = {}
    heads: dict[str, dict[str, Any]] = {}
    for r in ok:
        for c in r["commits"]:
            commits.setdefault(c["sha"], c)
        for b, head in r["heads"].items():
            heads.setdefault(b, head)
    return sorted(commits.values(), key=lambda c: c["at"], reverse=True), heads


def read(project: Any, since: str, *, git: Git = _git) -> dict[str, Any]:
    """The agent-attributable commits and branch heads on this computer since ``since`` (nothing attributed here):
    ``{"measured", "commits", "heads", "fresh", "default_branch", "cannot_see"}``."""
    sources = _sources(project)
    if not sources:
        _, why = wip.working_copy(project)
        return {"measured": False, "commits": [], "heads": {}, "fresh": None, "default_branch": None,
                "cannot_see": [f"its code is not on this computer ({why or 'no mirror and no working copy'})"]}
    dropped: list[str] = []
    every = [_one(project, kind, folder, since, git, dropped) for kind, folder in sources]
    ok = [r for r in every if r["measured"]]
    cannot = [f"the {r['kind']} was not read: {r['why']}" for r in every if not r["measured"]]
    if dropped:
        cannot.append(f"{len(dropped)} branch name(s) not read: not plain names")
    commits, heads = _merged(ok)
    return {"measured": bool(ok), "commits": commits, "heads": heads, "fresh": ok[-1]["fresh"] if ok else None,
            "default_branch": next((r["default"] for r in ok if r["default"]), None), "cannot_see": cannot}


__all__ = ["MAX_COMMITS", "TIMEOUT", "plain_ref", "read", "since_arg"]
