"""Commits made outside a hooked session, for the developer briefing (FR-DEV1-AC-8).

The briefing (kernel/devbrief.py) lists the sessions it has records of: builder cells, outside sessions the hooks
recorded, agents in the channel. A commit made with no hook installed, in a terminal or an IDE nobody connected, left
no record and was not listed. Here the repository itself says what happened since the person's last look:

- the commits since ``since`` on every branch of the project's ``repo.git`` (``git --git-dir log --all --since``)
  and, for an adopted or attached project, of its working copy on this machine (kernel/wip.py ``working_copy``);
- minus those a recorded session covers: each ``dev_session_recorded`` session's range from its start head to its
  end head (``git rev-list start..end``), and the heads its builder cells, gate rounds and merges judged;
- minus those Rihmasto made itself, by its kernel's git identity (kernel/lanes.py ``GIT_ID``: the scaffold, a
  contract revision, a merge) or a fix it committed (kernel/heal_fix.py ``GIT_ID``): never a nudge to connect hooks;
- each with its short id, author, time, subject, the task codes it names, a branch that holds it and whether main
  does.

With no repository to read it says not measured, with why and how, never an empty "none". Reading writes nothing.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from kernel.graph_records import object_of as _d

TASK = re.compile(r"\b(?:T-\d{1,6}|R-\d{1,6}|[A-Z][A-Z0-9]{1,9}-\d{1,6})\b")
MAX = 200
SHOWN = 20
TIMEOUT = 15
FORMAT = "--format=%H%x1f%an%x1f%aI%x1f%ae%x1f%s"
HEAD_KINDS = ("cell_ran", "gate", "merged")


def _git(args: list[str]) -> str | None:
    from kernel import git_guard  # no hook, no fsmonitor, nothing of the repository's own runs

    try:
        done = subprocess.run(["git", "--no-optional-locks", *git_guard.flags(), *args], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _where(project: Any) -> list[tuple[str, list[str]]]:
    """The repositories to read: Rihmasto's own (bare) and the working copy of an adopted or attached project."""
    out = []
    bare = project.path("repo.git")
    if bare.exists():
        out.append(("repo.git", ["--git-dir", str(bare)]))
    from kernel.wip import working_copy

    folder, _why = working_copy(project)
    if folder is not None and Path(folder).is_dir():
        out.append((str(folder), ["-C", str(folder)]))
    return out


def _log(base: list[str], since: str | None) -> list[dict[str, Any]] | None:
    raw = _git([*base, "log", "--all", f"-n{MAX}", FORMAT, *([f"--since={since}"] if since else [])])
    if raw is None:
        return None
    names, emails = _own_ids()
    rows = []
    for line in raw.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 5 and parts[1] not in names and parts[3].lower() not in emails:
            rows.append({"sha": parts[0], "short": parts[0][:8], "author": parts[1], "at": parts[2],
                         "subject": parts[4][:200], "tasks": sorted(set(TASK.findall(parts[4])))[:8]})
    return rows


def _own_ids() -> tuple[set[str], set[str]]:
    """Rihmasto's own git identities: its kernel's name, and the e-mails its kernel and its fixes commit with."""
    from kernel import heal_fix, lanes
    from kernel.ask_state_more import OWN_AUTHOR

    emails = {f.split("=", 1)[1].lower() for f in (*lanes.GIT_ID, *heal_fix.GIT_ID) if f.startswith("user.email=")}
    return {OWN_AUTHOR}, emails


def _covered(project: Any, base: list[str]) -> set[str]:
    """The commits a recorded session covers: its start..end range, and the heads cells, gates and merges judged."""
    from kernel.devsessions import sessions

    heads: set[str] = set()
    for rec in project.ledger().records():
        ev = _d(_d(rec).get("event"))
        pl = _d(ev.get("payload"))
        if ev.get("kind") in HEAD_KINDS:
            heads.update(str(pl[k]) for k in ("head", "revision") if pl.get(k))
    starts: dict[str, str] = {}
    for s in sessions(project):
        key = f"{s.get('harness')}|{s.get('session')}"
        if s.get("event") == "start" and s.get("head"):
            starts[key] = str(s["head"])
        elif s.get("event") == "end" and s.get("head"):
            heads.add(str(s["head"]))
            if key in starts:
                heads.update((_git([*base, "rev-list", f"{starts[key]}..{s['head']}"]) or "").split())
    return heads


def _branch(base: list[str], sha: str) -> tuple[str | None, bool]:
    raw = _git([*base, "branch", "--all", "--contains", sha, "--format=%(refname:short)"]) or ""
    names = [n.strip() for n in raw.splitlines() if n.strip()]
    on_main = any(n in ("main", "master", "origin/main", "origin/master") for n in names)
    return (next((n for n in names if n not in ("main", "master")), names[0] if names else None), on_main)


def _not_measured(project: Any) -> dict[str, Any]:
    from kernel.wip import working_copy

    _folder, why = working_copy(project)
    return {"measured": False, "items": [], "count": 0,
            "why": "this project has no repository on this machine to read" + (f": {why}" if why else ""),
            "how": "adopt or attach it from a folder here, or let its requirements be compiled so it gets one"}


def _is_covered(sha: str, covered: set[str]) -> bool:
    return sha in covered or any(len(c) >= 7 and sha.startswith(c) for c in covered)


def outside(project: Any, since: str | None) -> dict[str, Any]:
    """The commits since ``since`` no recorded session covers, newest first; not measured without a repository."""
    places = _where(project)
    if not places:
        return _not_measured(project)
    found: dict[str, dict[str, Any]] = {}
    read = 0
    for label, base in places:
        rows = _log(base, since)
        if rows is None:
            continue
        read += 1
        covered = _covered(project, base)
        for r in rows:
            if r["sha"] not in found and not _is_covered(r["sha"], covered):
                found[r["sha"]] = r | {"base": base, "where": label}
    if not read:
        return {"measured": False, "items": [], "count": 0, "why": "git could not read the project's repository",
                "how": "check that git is installed and on the path of the cockpit's machine"}
    items = sorted(found.values(), key=lambda r: r["at"], reverse=True)[:SHOWN]
    for r in items:          # the branches of the ones shown only: one read each
        r["branch"], r["on_main"] = _branch(r["base"], r["sha"])
    return {"measured": True, "since": since, "count": len(found),
            "items": [{k: r[k] for k in ("short", "author", "at", "subject", "tasks", "branch", "on_main")}
                      for r in items]}


__all__ = ["outside"]
