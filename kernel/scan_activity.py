"""Where work happened in one of a project's folders (FR-STA1, for kernel/project_scan.py): per day over ``DAYS``
days, its last change and what is not committed yet.

A git folder's commits are counted by their UTC day (``git log --format=%ct``), a plain folder's files by the day
they last changed. Git runs read only: no optional locks (git would otherwise refresh its index, a write), no
prompt, no fetch (kernel/material_git.py). A folder that is not on this computer says so.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

from kernel.material_git import git as git_read

DAYS = 14
RECENT = 7
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".godot", ".import", "dist", "build", ".cache",
             ".next", "target", "coverage"}
MAX_WALK = 40000


# -- activity per folder ---------------------------------------------------------------------------------------

def _days(now: dt.datetime) -> list[str]:
    return [(now.date() - dt.timedelta(days=DAYS - 1 - i)).isoformat() for i in range(DAYS)]


def _git_activity(path: Path, now: dt.datetime, rev: str | None = None, branch: str | None = None) -> dict[str, Any]:
    """A git folder's activity; at ``rev`` in Rihmasto's copy (a clone behind its fetched origin, read at the
    origin's head), with nothing uncommitted to say there."""
    days = _days(now)
    at_rev = [rev] if rev else []
    stamps = (git_read(path, "log", *at_rev, f"--since={DAYS + 1}.days", "--format=%ct", timeout=15) or "").split()
    dates = [dt.datetime.fromtimestamp(int(t), dt.UTC).date().isoformat() for t in stamps if t.isdigit()]
    daily = [dates.count(d) for d in days]           # by the day in UTC, as the folders' own dates
    last = (git_read(path, "log", "-1", *at_rev, "--format=%h%x09%cI%x09%s", timeout=10) or "").strip()
    head, at, subject = (last.split("\t", 2) + ["", "", ""])[:3] if last else ("", "", "")
    return {"kind": "git", "daily": daily, "recent": sum(daily[-RECENT:]), "unit": "commits",
            "last_at": at or None, "last": {"id": head, "subject": subject[:160]} if head else None,
            "uncommitted": None if rev else _uncommitted(path), "branch": branch or _branch(path)}


def _uncommitted(path: Path) -> int:
    return len([x for x in (git_read(path, "status", "--porcelain", timeout=15) or "").splitlines() if x.strip()])


def _branch(path: Path) -> str | None:
    return (git_read(path, "rev-parse", "--abbrev-ref", "HEAD", timeout=5) or "").strip() or None


def _folder_activity(path: Path, now: dt.datetime) -> dict[str, Any]:
    days = _days(now)
    index = {d: i for i, d in enumerate(days)}
    daily = [0] * DAYS
    newest: tuple[float, str] = (0.0, "")
    seen = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            seen += 1
            full = os.path.join(root, name)
            try:
                m = os.path.getmtime(full)
            except OSError:
                continue
            day = dt.datetime.fromtimestamp(m, dt.UTC).date().isoformat()
            if day in index:
                daily[index[day]] += 1
            if m > newest[0]:
                newest = (m, os.path.relpath(full, path).replace("\\", "/"))
        if seen > MAX_WALK:
            break
    last = dt.datetime.fromtimestamp(newest[0], dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if newest[0] else None
    return {"kind": "folder", "daily": daily, "recent": sum(daily[-RECENT:]), "unit": "files changed",
            "last_at": last, "last": {"path": newest[1]} if newest[1] else None, "uncommitted": None}


def activity(folder: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    """Where work happened in one folder over the last DAYS days, read only."""
    path = Path(folder["path"])
    if not folder.get("here"):
        return {"kind": folder.get("kind"), "here": False, "why": "not on this computer"
                + (f" (it is on {folder['machine']})" if folder.get("machine") else "")}
    try:
        got = (_git_activity(path, now, folder.get("rev"), folder.get("branch")) if folder.get("kind") == "git"
               else _folder_activity(path, now))
    except OSError as exc:
        return {"kind": folder.get("kind"), "here": True, "why": f"could not be read: {exc}"}
    return got | {"here": True}


__all__ = ["DAYS", "RECENT", "activity"]
