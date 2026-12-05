"""A project made of several repositories and folders (FR-PRT1).

A product rarely lives in one folder: its main repository, a deployment repository, a cockpit, a git-ignored build
run where the day's work happens. A project's **parts** are those other places, each a folder on this machine:

- a part is a **git** repository (its commits are read: the last one, how many in the last days, what is not
  committed yet) or a plain **folder** (its newest files are read);
- the project's own source (``upstream``) is always the main part; the others are added by a person, signed, and
  recorded in the project's ledger (``part_added``, ``part_removed``);
- ``status`` says, for every part, where work happened lately, so the Overview, Ask Rihma and the agents see the
  whole product, not one folder of it.

Nothing is copied or written into a part: Rihmasto reads them where they are.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "parts.json"
RECENT_DAYS = 7
NEWEST = 5
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".godot", ".import", "dist", "build", ".cache"}


def parts(project: Any) -> list[dict[str, Any]]:
    rows = project.read(FILE, [])
    return [r for r in rows if isinstance(r, dict) and r.get("path")] if isinstance(rows, list) else []


# Every git call reads only: no optional locks (git would otherwise refresh the index, a write), no prompt.
READ_ONLY = {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}


def _kind(path: Path) -> str:
    """git for a repository's own folder or a folder its commits hold; a folder the repository around it ignores or
    never tracked (a build run, a copy kept under another checkout) is read as a folder, from its files."""
    env = {**os.environ, **READ_ONLY}

    def ok(*args: str) -> bool:
        return subprocess.run(["git", *args], cwd=path, capture_output=True, env=env).returncode == 0

    if not ok("rev-parse", "--git-dir") or ok("check-ignore", "-q", "."):
        return "folder"
    return "git" if (path / ".git").exists() or ok("ls-files", "--error-unmatch", "--", ".") else "folder"


def _signed(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a person says what a project is made of")
    if not str(persona or "").strip():
        raise ValueError("a persona is needed")


def add(project: Any, path: str, *, label: str = "", person: str, persona: str) -> dict[str, Any]:
    """Add a folder on this machine as a part of the project, signed."""
    _signed(person, persona)
    where = Path(str(path or "")).expanduser()
    if not where.is_dir():
        raise ValueError(f"{where} is not a folder on this machine")
    key = os.path.normcase(str(where.resolve()))
    main = project.meta.get("upstream")
    if main and os.path.normcase(str(Path(main).resolve())) == key:
        raise ValueError("that folder is already the project's main source")
    rows = parts(project)
    if any(os.path.normcase(str(Path(r["path"]).resolve())) == key for r in rows):
        raise ValueError(f"{where} is already a part of this project")
    row = {"path": str(where.resolve()), "label": str(label or where.name).strip()[:80], "kind": _kind(where),
           "added": {"by": person.strip(), "persona": persona, "at": project.factory.clock.stamp()}}
    project.write(FILE, [*rows, row])
    project.log("part_added", {"path": row["path"], "label": row["label"], "kind": row["kind"],
                               "person": person.strip(), "persona": persona})
    return row


def remove(project: Any, path: str, *, person: str, persona: str) -> dict[str, Any]:
    """Take a part out of the project (its folder is untouched), signed."""
    _signed(person, persona)
    key = os.path.normcase(str(Path(str(path or "")).expanduser().resolve()))
    rows = parts(project)
    kept = [r for r in rows if os.path.normcase(str(Path(r["path"]).resolve())) != key]
    if len(kept) == len(rows):
        raise ValueError(f"{path} is not a part of this project")
    project.write(FILE, kept)
    project.log("part_removed", {"path": str(path), "person": person.strip(), "persona": persona})
    return {"removed": str(path), "parts": len(kept)}


def _git(path: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=path, capture_output=True, timeout=30, env={**os.environ, **READ_ONLY})
    return out.stdout.decode("utf-8", errors="replace").strip() if out.returncode == 0 else ""


def _git_status(path: Path, days: int) -> dict[str, Any]:
    last = _git(path, "log", "-1", "--format=%h%x09%cI%x09%s")
    head, at, subject = (last.split("\t", 2) + ["", "", ""])[:3] if last else ("", "", "")
    recent = _git(path, "rev-list", "--count", f"--since={days}.days", "HEAD")
    dirty = [x for x in _git(path, "status", "--porcelain").splitlines() if x.strip()]
    return {"last_commit": {"id": head, "at": at, "subject": subject[:160]} if head else None,
            "commits_recent": int(recent) if recent.isdigit() else 0, "uncommitted": len(dirty),
            "last_activity": at or None}


def _folder_status(path: Path, days: int) -> dict[str, Any]:
    since = time.time() - days * 86400
    newest: list[tuple[float, str]] = []
    changed = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            try:
                m = os.path.getmtime(os.path.join(root, name))
            except OSError:
                continue
            if m >= since:
                changed += 1
            newest.append((m, os.path.relpath(os.path.join(root, name), path).replace("\\", "/")))
    newest.sort(reverse=True)
    top = newest[:NEWEST]
    last = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(top[0][0])) if top else None
    return {"changed_recent": changed, "newest": [p for _, p in top], "last_activity": last}


def status(project: Any, *, days: int = RECENT_DAYS) -> list[dict[str, Any]]:
    """Every part of the project, the main source first: where work happened in the last `days` days."""
    main = project.meta.get("upstream") or (project.meta.get("attached") or {}).get("repo")
    rows = ([{"path": str(main), "label": "main", "main": True}] if main else []) + parts(project)
    out = []
    for r in rows:
        where = Path(r["path"])
        row = {"path": r["path"], "label": r.get("label") or where.name, "main": bool(r.get("main"))}
        if not where.is_dir():
            out.append(row | {"reachable": False, "why": "not on this machine"})
            continue
        kind = r.get("kind") or _kind(where)
        try:
            seen = _git_status(where, days) if kind == "git" else _folder_status(where, days)
        except (OSError, subprocess.SubprocessError) as exc:
            seen = {"why": f"not read: {exc}"}
        out.append(row | {"reachable": True, "kind": kind} | seen)
    return out


def summary(project: Any) -> str:
    """One line per part, for Ask Rihma and an agent's brief."""
    lines = []
    for s in status(project):
        if not s.get("reachable"):
            lines.append(f"- {s['label']} ({s['path']}): {s.get('why')}")
        elif s.get("kind") == "git":
            last = s.get("last_commit") or {}
            lines.append(f"- {s['label']} ({s['path']}): {s.get('commits_recent', 0)} commit(s) in {RECENT_DAYS} days, "
                         f"last {last.get('at', '?')[:16]} \"{last.get('subject', '')}\"; "
                         f"{s.get('uncommitted', 0)} uncommitted")
        else:
            lines.append(f"- {s['label']} ({s['path']}): {s.get('changed_recent', 0)} file(s) changed in "
                         f"{RECENT_DAYS} days; newest: {', '.join(s.get('newest') or []) or 'none'}")
    return "\n".join(lines)


__all__ = ["add", "parts", "remove", "status", "summary"]
