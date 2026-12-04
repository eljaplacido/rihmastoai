"""Folders where work happens that no project claims, and the question which project each belongs to (FR-PRT1-AC-4).

A project is its main source plus its parts (kernel/project_parts.py). Work also happens in folders nobody added:
a Claude Code or Cursor session opened somewhere else, a repository cloned beside the project's own. ``candidates``
finds them, by rule and reading only:

- the working folders (cwd) of recent Claude Code sessions (``~/.claude/projects``: the first rows of the newest
  sessions, kernel/origin_sessions.py) and the folders Cursor opened (``workspaceStorage/*/workspace.json``);
- git repositories next to a project's folders (the same parent folder);

each active within the window (14 days by default). It keeps only folders the cockpit may read
(kernel/source_guard.py) and drops a folder a project already claims (one of its folders, or inside one:
kernel/project_origin.py ``project_of``), the Rihmasto home, temporary folders and the ones a person dismissed.

Each candidate carries a guess with its basis: the project whose repository has the same origin, the project whose
folder it holds (a session started one level up), or the project with the closest name; and the question "Which
project does <folder> belong to?" with its answers: add it as a part of the guessed project (the ``add_part``
operation, signed), of another project, adopt it as a new project, or not a project (``dismiss``, signed, kept in
``<home>/folders/unclaimed.json`` and logged in the factory's ledger as ``folder_unclaimed_dismissed``). Folders
are one list for the whole platform, never a project's.
"""

from __future__ import annotations

import difflib
import json
import tempfile
import time
from pathlib import Path
from typing import Any

from kernel import origin_sessions as osess
from kernel.local_agents import _cursor_appdata, _norm, _uri_to_path

DAYS = 14
MAX_DIRS = 400
MAX_CANDIDATES = 40
FILE = Path("folders") / "unclaimed.json"
TEMP_NAMES = {"temp", "tmp", ".tmp"}


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _claude(home: Path, since: float) -> dict[str, tuple[float, str]]:
    """Each cwd a recent Claude Code session recorded, with its newest activity."""
    root = home / ".claude" / "projects"
    out: dict[str, tuple[float, str]] = {}
    try:
        dirs = sorted(d for d in root.iterdir() if d.is_dir())[:MAX_DIRS] if root.is_dir() else []
    except OSError:
        dirs = []
    for d in dirs:
        files = [f for f in osess._sessions(d)[:osess.SESSIONS_READ] if _mtime(f) >= since]
        for f in files:
            for cwd in osess._cwds(f):
                if cwd not in out or out[cwd][0] < _mtime(f):
                    out[cwd] = (_mtime(f), "claude_code")
    return out


def _cursor(home: Path, appdata: Path | None, since: float) -> dict[str, tuple[float, str]]:
    """Each folder Cursor opened recently (its workspace's newest file)."""
    base = _cursor_appdata(home, appdata) / "Cursor" / "User" / "workspaceStorage"
    out: dict[str, tuple[float, str]] = {}
    try:
        entries = sorted(base.iterdir())[:MAX_DIRS] if base.is_dir() else []
    except OSError:
        entries = []
    for d in entries:
        when = max((_mtime(p) for p in (d, d / "workspace.json", d / "state.vscdb")), default=0.0)
        if when < since:
            continue
        try:
            doc = json.loads((d / "workspace.json").read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        opened = _uri_to_path(doc.get("folder") or "") if isinstance(doc, dict) else None
        if opened and (opened not in out or out[opened][0] < when):
            out[opened] = (when, "cursor")
    return out


def _git_activity(folder: Path) -> float:
    git = folder / ".git"
    return max((_mtime(git / n) for n in ("index", "HEAD", "FETCH_HEAD")), default=0.0) if git.exists() else 0.0


def _beside(index: list[dict[str, Any]], since: float) -> dict[str, tuple[float, str]]:
    """Git repositories in the same parent folder as a project's folders, active within the window."""
    out: dict[str, tuple[float, str]] = {}
    parents = {Path(r["path"]).parent for r in index if Path(r["path"]).is_dir()}
    for parent in sorted(parents)[:MAX_DIRS]:
        try:
            kids = [k for k in parent.iterdir() if k.is_dir()][:MAX_DIRS]
        except OSError:
            continue
        for k in kids:
            when = _git_activity(k)
            if when >= since:
                out.setdefault(_norm(k), (when, "next_to"))
    return out


def dismissed(factory: Any) -> list[dict[str, Any]]:
    from kernel.store import read_json

    try:
        got = read_json(Path(factory.home) / FILE, {}) or {}
    except (OSError, ValueError):
        return []
    rows = got.get("dismissed") if isinstance(got, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and r.get("norm")]


def temporary(norm: str) -> bool:
    """A temporary folder: the system's, or one named temp or tmp."""
    temp = _norm(tempfile.gettempdir())
    return norm == temp or norm.startswith(temp + "/") or bool(TEMP_NAMES & set(norm.split("/")))


def _skipped(factory: Any, norm: str, index: list[dict[str, Any]], gone: set[str]) -> bool:
    """A folder that is not asked about: claimed, Rihmasto's home, temporary, dismissed, missing or not readable."""
    from kernel import project_origin, source_guard

    if norm in gone or osess.relation(norm, _norm(factory.home)) in ("same", "inside", "parent") or temporary(norm):
        return True
    if project_origin.project_of(factory, norm, index=index) is not None:
        return True
    path = Path(norm)
    return not path.is_dir() or bool(source_guard._refused(path.resolve(), factory.home))


def _origins(index: list[dict[str, Any]]) -> dict[str, str]:
    """Each project's repository origin key, by project (its first folder that has one)."""
    from kernel import material_git

    out: dict[str, str] = {}
    for r in index:
        if r["pid"] in out or not (Path(r["path"]) / ".git").exists():
            continue
        key = material_git.same_origin_key(material_git.origin(Path(r["path"])))
        if key:
            out[r["pid"]] = key
    return out


def _by_origin(norm: str, origins: dict[str, str], titles: dict[str, str]) -> dict[str, Any] | None:
    from kernel import material_git

    if not (Path(norm) / ".git").exists():
        return None
    key = material_git.same_origin_key(material_git.origin(Path(norm)))
    hit = next((pid for pid, k in origins.items() if key and k == key and pid in titles), None)
    return None if hit is None else {"project": hit, "title": titles[hit], "how": "same_origin",
                                     "basis": f"its repository has the same origin as {titles[hit]}'s ({key})"}


def _by_parent(norm: str, index: list[dict[str, Any]], titles: dict[str, str]) -> dict[str, Any] | None:
    r = next((r for r in index if r["pid"] in titles and osess.relation(norm, r["norm"]) == "parent"), None)
    return None if r is None else {"project": r["pid"], "title": titles[r["pid"]], "how": "parent",
                                   "basis": f"it holds {titles[r['pid']]}'s folder {r['path']}"}


def _by_name(norm: str, index: list[dict[str, Any]], titles: dict[str, str]) -> dict[str, Any] | None:
    names = {t.lower(): pid for pid, t in titles.items()}
    names |= {Path(r["norm"]).name: r["pid"] for r in index if r["pid"] in titles}
    close = difflib.get_close_matches(Path(norm).name.lower(), list(names), n=1, cutoff=0.6)
    if not close:
        return None
    pid = names[close[0]]
    return {"project": pid, "title": titles[pid], "how": "name", "basis": f"its name is close to {close[0]!r}"}


def guess(factory: Any, norm: str, index: list[dict[str, Any]], origins: dict[str, str]) -> dict[str, Any] | None:
    """The project the folder most likely belongs to, with the basis of the guess: the same repository origin, the
    folder holding a project's folder, else the closest name; None when nothing points."""
    titles = {p.pid: str(p.meta.get("title") or p.pid) for p in factory.projects() if not p.pid.startswith("_")}
    return (_by_origin(norm, origins, titles) or _by_parent(norm, index, titles)
            or _by_name(norm, index, titles))


def _options(norm: str, g: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = [{"id": "add_part", "project": g["project"], "label": f"Add as a part of {g['title']}"}] if g else []
    return out + [{"id": "another", "label": "Another project…"},
                  {"id": "adopt", "label": "Adopt as a new project", "route": "#/projects", "control": "adopt_project"},
                  {"id": "not_a_project", "label": "Not a project"}]


def candidates(factory: Any, home: Path | None = None, days: int = DAYS, *,
               appdata: Path | None = None) -> dict[str, Any]:
    """The folders no project claims where work happened in the last ``days`` days, newest first, each with its
    guess and its question. Reads only."""
    from kernel import project_origin

    user = Path(home) if home is not None else Path.home()
    since = factory.clock.now().timestamp() - days * 86400
    index = project_origin.folder_index(factory, fresh=True)
    found: dict[str, tuple[float, str]] = {}
    for part in (_claude(user, since), _cursor(user, appdata, since), _beside(index, since)):
        for norm, (when, how) in part.items():
            if norm not in found or found[norm][0] < when:
                found[norm] = (when, how)
    gone = {r["norm"] for r in dismissed(factory)}
    keep = [(n, w, h) for n, (w, h) in found.items() if not _skipped(factory, n, index, gone)]
    keep.sort(key=lambda x: -x[1])
    origins = _origins(index) if keep else {}
    rows = []
    for norm, when, how in keep[:MAX_CANDIDATES]:
        g = guess(factory, norm, index, origins)
        rows.append({"path": norm, "name": Path(norm).name, "last_at": _iso(when), "seen": how, "guess": g,
                     "question": f"Which project does {norm} belong to?", "options": _options(norm, g)})
    said = (f"{len(rows)} folder{'s' * (len(rows) != 1)} where work happened in the last {days} days belong to no "
            "project."
            if rows else f"Every folder where work happened in the last {days} days belongs to a project.")
    return {"folders": rows, "days": days, "said": said, "scope": "platform",
            "how": "Folders appear here when a Claude Code or Cursor session works in them, or another folder next to "
                   "a project's folder changes, and no project has them as its folder or a part."}


def dismiss(factory: Any, path: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """A person says a folder is not a project: it is no longer asked about. Signed, kept and logged."""
    from kernel.canon import DecisionRefused
    from kernel.learn import factory_project
    from kernel.people import PERSONAS, is_person
    from kernel.store import updating_json

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a folder is dismissed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"{persona!r} is not a persona")
    raw = str(path or "").strip()
    if not raw:
        raise ValueError("path names the folder that is not a project")
    norm = _norm(raw)
    row = {"path": raw, "norm": norm, "by": person, "persona": persona, "at": factory.clock.stamp(),
           "reason": str(reason or "")[:300]}
    with updating_json(Path(factory.home) / FILE, {}) as doc:
        doc["dismissed"] = [r for r in doc.get("dismissed") or [] if r.get("norm") != norm] + [row]
    factory_project(factory).log("folder_unclaimed_dismissed", {"path": raw, "person": person, "persona": persona,
                                                                "reason": row["reason"]})
    return {"dismissed": row, "scope": "platform"}


__all__ = ["DAYS", "candidates", "dismiss", "dismissed", "guess"]
