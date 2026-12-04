"""What coding agents' own sessions say is open in a project (FR-STA1, the status area): the to-do lists their
sessions keep and the next steps in their memory.

The owner's organic board reads the work where it organically happens: a Claude Code session keeps its own to-do
list (the ``TodoWrite`` tool's ``todos``, or the ``TaskCreate`` and ``TaskUpdate`` tools' tasks) and the agent's
memory notes say what comes next. kernel/origin_sessions.py already finds the session folders of a project's main
folder and every part by the cwd their sessions record; this module reads, from each of those folders:

- the **to-do list** of its newest sessions: the last list a session wrote is its current one; done and cancelled
  items are left out (the organic board's rule), pending ones are Backlog and in-progress ones In progress, each
  with the session it came from and when;
- the **next steps** in its memory notes (``memory/*.md``): unticked check-boxes, lines under a heading that
  says next (``## Next steps``), and lines that start with ``Next:``. In the folder that holds the project, a
  note that names the session it came from (``originSessionId``) is read only when the swarm keeps that
  session for the project, so another project's notes in the same folder never reach its Board.

Only the end of a session is read (``TAIL_BYTES``), where its current list is, so a session of hundreds of
megabytes costs a few. Nothing is written; a file that cannot be read gives nothing.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

TAIL_BYTES = 3 * 1024 * 1024
SESSIONS = 6                     # the newest sessions read per folder
MEMORY_FILES = 25
STEPS_PER_FILE = 8
NEXT_HEAD = re.compile(r"^\s*(#{1,6}\s+|\*\*)\s*(next|next steps|todo|to do|open|follow[- ]ups?|pending|remaining)\b",
                       re.I)
# "Next: ...", "- **Pending:** ...", "Remaining - ...": the words may be bold, with the colon inside or outside it.
NEXT_WORDS = r"(?:next(?: steps?)?|pending|remaining|still to do|to ?do|open items?|follow[- ]ups?)"
NEXT_LINE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?" + NEXT_WORDS + r"(?:\*\*)?\s*[:\-]\s*(?:\*\*)?\s*(.+)$", re.I)
BOX = re.compile(r"^\s*[-*]\s+\[ \]\s+(.+?)\s*$")
BULLET = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.+?)\s*$")
ORIGIN = re.compile(r"(?m)^\s*originSessionId:\s*['\"]?([\w-]+)")
TODO_TOOLS = ('"TodoWrite"', '"TaskCreate"', '"TaskUpdate"')
TOOL_WORDS = {"claude-code": "Claude Code", "cursor": "Cursor"}


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tail(path: Path) -> list[str]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > TAIL_BYTES:
                fh.seek(size - TAIL_BYTES)
            raw = fh.read(TAIL_BYTES).decode("utf-8", "replace")
    except OSError:
        return []
    lines = raw.splitlines()
    return lines[1:] if size > TAIL_BYTES else lines      # the first line of a tail may be cut


def _uses(row: dict[str, Any]) -> list[dict[str, Any]]:
    msg = said if isinstance(said := row.get("message"), dict) else {}
    content = parts if isinstance(parts := msg.get("content"), list) else []
    return [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]


def _tool_uses(path: Path) -> list[dict[str, Any]]:
    """The to-do tools' calls at the end of a session, oldest first."""
    out = []
    for raw in _tail(path):
        if not any(t in raw for t in TODO_TOOLS):
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        out += [u for u in _uses(row) if isinstance(u.get("input"), dict)]
    return out


def _keep_use(use: dict[str, Any], state: dict[str, Any]) -> None:
    """One call: a TodoWrite replaces the list; TaskCreate adds a task (numbered as the tool numbers them),
    TaskUpdate changes its status."""
    name, inp, tasks = use.get("name"), use["input"], state["tasks"]
    if name == "TodoWrite" and isinstance(inp.get("todos"), list):
        state["last"] = [t for t in inp["todos"] if isinstance(t, dict) and t.get("content")]
    elif name == "TaskCreate" and inp.get("subject"):
        tasks[str(len(tasks) + 1)] = {"content": str(inp["subject"]), "status": "pending"}
    elif name == "TaskUpdate" and str(inp.get("taskId")) in tasks and inp.get("status"):
        tasks[str(inp["taskId"])]["status"] = str(inp["status"])


def todos_of(path: Path) -> list[dict[str, Any]]:
    """The session's current to-do list: its last TodoWrite, or the tasks its TaskCreate and TaskUpdate kept."""
    state: dict[str, Any] = {"last": None, "tasks": {}}
    for use in _tool_uses(path):
        _keep_use(use, state)
    rows = state["last"] if state["last"] is not None else list(state["tasks"].values())
    return [{"title": " ".join(str(t.get("content")).split())[:240], "status": str(t.get("status") or "pending")}
            for t in rows if str(t.get("status") or "pending") not in ("completed", "cancelled", "deleted")]


def _sessions(d: Path) -> list[Path]:
    try:
        return sorted((p for p in d.glob("*.jsonl") if p.is_file()), key=lambda p: p.stat().st_mtime,
                      reverse=True)[:SESSIONS]
    except OSError:
        return []


def next_steps(text: str) -> list[tuple[int, str]]:
    """The next steps a memory note says: unticked boxes, bullets under a "next" heading, "Next:" lines."""
    out: list[tuple[int, str]] = []
    under = False
    for i, line in enumerate(text.splitlines(), 1):
        if NEXT_HEAD.match(line):
            under = True
            continue
        if line.lstrip().startswith("#"):
            under = False
        box, nxt = BOX.match(line), NEXT_LINE.match(line)
        bullet = BULLET.match(line) if under else None
        got = (box or nxt or bullet)
        if got:
            words = " ".join(got.group(1).split())[:240]
            if len(words) > 6 and not words.startswith("["):
                out.append((i, words))
        if len(out) >= STEPS_PER_FILE:
            break
    return out


def _mine(text: str, only: set[str] | None) -> bool:
    """Whether a memory note is the project's: in the folder that holds it (``only``: the sessions the swarm keeps),
    a note that names the session it came from is the project's only when that session is one of them; a note of
    another project's session in the same folder never reaches this project's Board."""
    if only is None:
        return True
    m = ORIGIN.search(text[:4096])
    return m is None or m.group(1) in only


def _memory(d: Path, only: set[str] | None = None) -> list[dict[str, Any]]:
    mem = d / "memory"
    try:
        files = sorted((p for p in mem.glob("*.md") if p.is_file()), key=lambda p: p.stat().st_mtime,
                       reverse=True)[:MEMORY_FILES] if mem.is_dir() else []
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")[:64 * 1024]
            at = _iso(f.stat().st_mtime)
        except OSError:
            continue
        if not _mine(text, only):
            continue
        out.extend({"title": words, "status": "next", "path": str(f), "line": line, "at": at}
                   for line, words in next_steps(text))
    return out


def _picked(row: dict[str, Any], d: Path, keep: set[str] | None) -> list[Path]:
    """The sessions read in one folder: its newest; in the folder that holds the project, only those the swarm
    keeps because they touched the project's files (kernel/agent_sessions.py)."""
    if row.get("match") != "parent" or keep is None:
        return _sessions(d)
    return sorted((Path(p) for p in keep if Path(p).parent == d), key=lambda p: p.name)[:SESSIONS]


def _todos(s: Path, folder: Any) -> list[dict[str, Any]]:
    try:
        at = _iso(s.stat().st_mtime)
    except OSError:
        at = None
    return [t | {"session": s.stem, "path": str(s), "at": at, "folder": folder, "tool": "claude-code"}
            for t in todos_of(s)]


def _why(row: dict[str, Any], picked: list[Path], todos: int, steps: int) -> str:
    """Why a folder gave what it gave, kept with the scan."""
    if row.get("match") == "parent" and not picked:
        return "the folder that holds the project: none of its sessions touched the project's files"
    if todos or steps:
        return f"{todos} open to-do(s), {steps} next step(s)"
    return (f"{len(picked)} session(s) read: nothing open in their to-do lists, and no next step in the memory "
            "notes (a line under a Next or Pending heading, or one that starts with Next:, Pending: or Remaining:)")


def said(todo: dict[str, Any]) -> str:
    """Where a to-do came from, naming its tool: "a Cursor session's to-do list"."""
    return f"a {TOOL_WORDS.get(str(todo.get('tool')), 'coding agent')} session's to-do list"


def read(found: list[dict[str, Any]], keep: set[str] | None = None,
         cursor: dict[str, Any] | None = None) -> dict[str, Any]:
    """The to-dos and next steps of every session folder found for the project (origin_sessions rows), with what
    was read per folder and why nothing was taken. ``keep``: the transcripts the swarm keeps for the project.
    ``cursor``: origin_sessions' Cursor transcript folders, whose sessions' to-dos are read the same way
    (kernel/cursor_work.py, FR-STA1-AC-14); each to-do and each folder row names its tool."""
    todos, steps, read_sessions, said = [], [], 0, []
    for row in found:
        d = Path(str(row.get("dir") or ""))
        if not d.is_dir():
            continue
        picked = _picked(row, d, keep)
        read_sessions += len(picked)
        got = [t for s in picked for t in _todos(s, row.get("folder"))]
        only = {s.stem for s in picked} if row.get("match") == "parent" else None
        mine = [x | {"folder": row.get("folder")} for x in _memory(d, only)] if picked else []
        todos.extend(got)
        steps.extend(mine)
        said.append({"cwd": row.get("cwd"), "match": row.get("match"), "sessions": len(picked),
                     "todos": len(got), "steps": len(mine), "why": _why(row, picked, len(got), len(mine)),
                     "tool": "claude-code"})
    if cursor:
        from kernel import cursor_work

        more = cursor_work.read(cursor)
        todos.extend(more["todos"])
        said.extend(more["read"])
        read_sessions += more["sessions_read"]
    return {"todos": todos, "steps": steps, "sessions_read": read_sessions, "folders": len(found), "read": said}


__all__ = ["TOOL_WORDS", "next_steps", "read", "said", "todos_of"]
