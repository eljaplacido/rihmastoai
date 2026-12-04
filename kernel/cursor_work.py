"""What a Cursor agent session's own to-do list says is open (FR-STA1-AC-14): the organic Board reads it like a Claude
Code session's (kernel/session_work.py).

kernel/origin_sessions.py ``cursor`` finds the Cursor transcript folders of a project's folders
(``~/.cursor/projects/<slug>``). Cursor keeps each agent session there as ``agent-transcripts/<id>/<id>.jsonl``
(older versions: ``agent-transcripts/<id>.jsonl``), rows of the same shape as Claude Code's
(``{role, message: {content: [{type: "tool_use", name, input}]}}``). Its to-do tool is ``TodoWrite`` or
``todo_write``, with ``{merge, todos: [{id, content, status}]}``: ``merge`` false replaces the list, true updates
the items it names by id. The last list of each of the newest sessions is its current one; completed and cancelled
items are left out. A folder with no transcripts says so, never a 0. Nothing is written.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kernel.session_work import SESSIONS, _iso, _tail, _uses

TODO_NAMES = ("TodoWrite", "todo_write")
DONE = ("completed", "cancelled", "canceled", "deleted")
NO_TRANSCRIPTS = "Cursor keeps no agent transcripts for this folder"


def transcripts(d: Path) -> list[Path]:
    """The newest agent transcripts of one Cursor project folder, nested and flat layouts both."""
    base = d / "agent-transcripts"
    try:
        files = [p for p in (*base.glob("*.jsonl"), *base.glob("*/*.jsonl")) if p.is_file()] if base.is_dir() else []
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:SESSIONS]
    except OSError:
        return []


def _apply(inp: dict[str, Any], current: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """One to-do call: merge false (or absent) replaces the list; merge true updates or adds the items by id."""
    out = dict(current) if inp.get("merge") else {}
    for t in inp.get("todos") or []:
        if not isinstance(t, dict):
            continue
        key = str(t.get("id") or t.get("content") or "")
        if key:
            out[key] = {**out.get(key, {}), **{k: v for k, v in t.items() if v is not None}}
    return out


def todos_of(path: Path) -> list[dict[str, Any]]:
    """The session's current open to-dos, in the order the agent wrote them."""
    current: dict[str, dict[str, Any]] = {}
    for raw in _tail(path):
        if not any(f'"{n}"' in raw for n in TODO_NAMES):
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        for use in _uses(row):
            inp = use.get("input")
            if use.get("name") in TODO_NAMES and isinstance(inp, dict) and isinstance(inp.get("todos"), list):
                current = _apply(inp, current)
    return [{"title": " ".join(str(t["content"]).split())[:240], "status": str(t.get("status") or "pending")}
            for t in current.values() if t.get("content") and str(t.get("status") or "pending") not in DONE]


def lane_todos(d: Any) -> list[dict[str, Any]]:
    """A Cursor lane's open to-dos for the Swarm (CO-6), in Claude Code's shape (``content``, ``status``): those of
    the folder's newest agent transcript; [] when there is none or it cannot be read."""
    if not d:
        return []
    try:
        files = transcripts(Path(str(d)))
        return [{"content": t["title"], "status": t["status"]} for t in todos_of(files[0])] if files else []
    except OSError:
        return []


def _todos(s: Path, folder: Any) -> list[dict[str, Any]]:
    try:
        at = _iso(s.stat().st_mtime)
    except OSError:
        at = None
    return [t | {"session": s.stem, "path": str(s), "at": at, "folder": folder, "tool": "cursor"}
            for t in todos_of(s)]


def _row(cwd: Any, folder: Any, sessions: int, todos: int, why: str) -> dict[str, Any]:
    return {"cwd": cwd, "match": "same", "sessions": sessions, "todos": todos, "steps": 0, "why": why,
            "tool": "cursor", "folder": folder}


def read(cursor: dict[str, Any] | None) -> dict[str, Any]:
    """The open to-dos of every Cursor transcript folder found for the project (origin_sessions' ``cursor``), with
    what was read per folder and why nothing was taken; a workspace with no transcripts says why."""
    cursor = cursor or {}
    todos: list[dict[str, Any]] = []
    said: list[dict[str, Any]] = []
    read_n = 0
    seen = set()
    for t in cursor.get("transcripts") or []:
        files = transcripts(Path(str(t.get("dir") or "")))
        got = [x for s in files for x in _todos(s, t.get("folder"))]
        read_n += len(files)
        todos.extend(got)
        seen.add(t.get("folder"))
        why = (f"{len(got)} open to-do(s)" if got else f"{len(files)} Cursor session(s) read: nothing open in their "
               "to-do lists") if files else NO_TRANSCRIPTS
        said.append(_row(t.get("path"), t.get("folder"), len(files), len(got), why))
    for w in cursor.get("found") or []:          # a workspace opened on a folder that has no transcripts at all
        if w.get("folder") not in seen:
            seen.add(w.get("folder"))
            said.append(_row(w.get("path"), w.get("folder"), 0, 0, NO_TRANSCRIPTS))
    return {"todos": todos, "read": said, "sessions_read": read_n}


__all__ = ["NO_TRANSCRIPTS", "TODO_NAMES", "lane_todos", "read", "todos_of", "transcripts"]
