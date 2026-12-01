"""The Claude Code and Cursor session folders that belong to a project, for kernel/project_origin.py.

A project's work happens in its main folder and in each of its parts (kernel/project_parts.py), and an agent's
session is recorded under the folder it was started in:

- **Claude Code** keeps one folder per working directory under ``~/.claude/projects/``. The folder's name is the
  working directory with every character that is not a letter or a digit turned into ``-``, so two directories can
  share a name and the name alone never proves which one it was. Every row of a session (``*.jsonl``) records its
  ``cwd``: a folder belongs to the project when a row's cwd is one of the project's folders (``same``), inside one
  (``inside``), or the folder that holds one (``parent``: a session started one or two levels up, which may also be about
  other projects there, so it is said apart and never counted as the project's own);
- **Cursor** keeps a workspace per opened folder (``workspaceStorage/*/workspace.json`` names it) and its agent
  transcripts and terminals under ``~/.cursor/projects/<the folder, as a slug>``.

Only the first rows of a session are read (its cwd is there), the newest sessions first, so a session of hundreds
of megabytes costs a few kilobytes. Nothing is written; a folder that cannot be read is said, never guessed.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any

from kernel.local_agents import _cursor_appdata, _cursor_slug, _norm, _uri_to_path

HEAD_BYTES = 32 * 1024
SESSIONS_READ = 12              # the newest sessions of one folder read for their cwd
MAX_DIRS = 40
PARENT_LEVELS = 2               # a session started at most two folders above a project folder is said as its parent
_cwd_seen: dict[tuple[str, float], list[str]] = {}       # (session file, its mtime) -> the cwds its first rows name


def encode(path: str) -> str:
    """Claude Code's folder name for a working directory: every non-alphanumeric character as ``-``."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path).rstrip("\\/"))


def relation(cwd: str, folder: str) -> str | None:
    """How a session's cwd stands to a project folder (both normalised): same, inside, parent or None."""
    if cwd == folder:
        return "same"
    if folder.startswith(cwd + "/"):
        near = folder[len(cwd) + 1:].count("/") < PARENT_LEVELS
        return "parent" if near and _deep_enough(cwd) else None
    return "inside" if cwd.startswith(folder + "/") else None


def _deep_enough(cwd: str) -> bool:
    """A parent counts when it is a real working folder: not a drive's top, nor the person's home itself."""
    home = _norm(Path.home())
    return cwd.count("/") >= 2 and cwd != home and not home.startswith(cwd + "/")


def _cwds(path: Path) -> list[str]:
    """The cwds the session's first rows record, normalised (cached by the file's modification time)."""
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return []
    if key not in _cwd_seen:
        found: list[str] = []
        try:
            with path.open("rb") as fh:
                head = fh.read(HEAD_BYTES).decode("utf-8", "replace").splitlines()
        except OSError:
            head = []
        for raw in head[:-1] if len(head) > 1 else head:      # the last line may be cut mid-row
            row = _row(raw)
            cwd = row.get("cwd") if isinstance(row.get("cwd"), str) else None
            if cwd and _norm(cwd) not in found:
                found.append(_norm(cwd))
        _cwd_seen[key] = found
    return _cwd_seen[key]


def _row(raw: str) -> dict[str, Any]:
    try:
        row = json.loads(raw)
    except ValueError:
        return {}
    return row if isinstance(row, dict) else {}


def _sessions(d: Path) -> list[Path]:
    try:
        return sorted((p for p in d.glob("*.jsonl") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []


def _candidate(name: str, encoded: list[str]) -> bool:
    """Whether a Claude folder's name could be one of the folders, inside one, or a parent of one."""
    low = name.lower()
    return any(low == e or low.startswith(e + "-") or e.startswith(low + "-") for e in encoded)


def best(path: str | None, folders: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
    """The project folder a path stands closest to: the same folder, else the deepest folder it is inside, else the
    nearest folder it holds; and how."""
    found = [(fo, how) for fo in folders if path and (how := relation(path, fo["norm"]))]
    if not found:
        return None, None
    order = ("same", "inside", "parent")
    fo, how = min(found, key=lambda x: (order.index(x[1]), len(x[0]["norm"]) * (1 if x[1] == "parent" else -1)))
    return fo, how


def _claude_dir(d: Path, folders: list[dict[str, Any]]) -> dict[str, Any] | None:
    files = _sessions(d)
    for f in files[:SESSIONS_READ]:
        for cwd in _cwds(f):
            fo, how = best(cwd, folders)
            if fo is not None:
                return {"dir": str(d), "cwd": cwd, "folder": fo["label"], "path": fo["path"], "match": how,
                        "sessions": len(files), "last_at": _iso(files[0])}
    return None


def claude(folders: list[dict[str, Any]], *, home: Path) -> dict[str, Any]:
    """The Claude Code session folders whose sessions ran in, inside or just above the project's folders."""
    root = home / ".claude" / "projects"
    if not root.is_dir():
        return {"found": [], "why": f"Claude Code keeps no sessions here ({root} is not there)"}
    encoded = [encode(f["path"]).lower() for f in folders]
    try:
        dirs = [d for d in root.iterdir() if d.is_dir() and _candidate(d.name, encoded)]
    except OSError as exc:
        return {"found": [], "why": f"{root} could not be read: {exc}"}
    found = [row for d in sorted(dirs)[:MAX_DIRS] if (row := _claude_dir(d, folders))]
    found.sort(key=lambda r: ("same", "inside", "parent").index(r["match"]))
    return {"found": found, "why": None if found else "no Claude Code session ran in these folders"}


def _iso(path: Path) -> str | None:
    try:
        return dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OSError:
        return None


def _cursor_workspaces(base: Path, folders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    try:
        entries = sorted(base.iterdir()) if base.is_dir() else []
    except OSError:
        entries = []
    for d in entries:
        try:
            doc = json.loads((d / "workspace.json").read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        opened = _uri_to_path(doc.get("folder") or "") if isinstance(doc, dict) else None
        fo, how = best(opened, folders)
        if fo is not None:
            out.append({"workspace": str(d), "opened": opened, "folder": fo["label"], "path": fo["path"],
                        "match": how})
    return out


def cursor(folders: list[dict[str, Any]], *, home: Path, appdata: Path | None = None) -> dict[str, Any]:
    """The Cursor workspaces opened on the project's folders and their agent-transcript folders."""
    base = _cursor_appdata(home, appdata) / "Cursor" / "User" / "workspaceStorage"
    proj_root = home / ".cursor" / "projects"
    if not (base.is_dir() or proj_root.is_dir()):
        return {"found": [], "transcripts": [], "why": "Cursor keeps no workspaces here"}
    slugs = {_cursor_slug(Path(f["path"])): f for f in folders}
    try:
        dirs = sorted(d for d in proj_root.iterdir() if d.is_dir()) if proj_root.is_dir() else []
    except OSError:
        dirs = []
    transcripts = [{"dir": str(d), "folder": slugs[d.name.lower()]["label"], "path": slugs[d.name.lower()]["path"]}
                   for d in dirs if d.name.lower() in slugs]
    found = _cursor_workspaces(base, folders)
    return {"found": found, "transcripts": transcripts,
            "why": None if found or transcripts else "no Cursor workspace was opened on these folders"}


def sessions(folders: list[dict[str, Any]], *, home: Path | None = None,
             appdata: Path | None = None) -> dict[str, Any]:
    """Both tools' session folders for the given project folders (each ``{"path", "label"}``)."""
    user_home = home if home is not None else Path(os.path.expanduser("~"))
    rows = [dict(f, norm=_norm(f["path"])) for f in folders if f.get("path")]
    return {"claude_code": claude(rows, home=user_home), "cursor": cursor(rows, home=user_home, appdata=appdata)}


__all__ = ["best", "claude", "cursor", "encode", "relation", "sessions"]
