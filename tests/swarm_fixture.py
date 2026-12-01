"""A coding agent's home with Claude Code sessions in it, for the agent swarm's tests (FR-SWM1): generic folders and
made-up session ids, never a real project's.

``claude_session`` writes one Claude Code session as Claude Code keeps it (``~/.claude/projects/<the folder, every
character that is not a letter or a digit as '-'>/<session id>.jsonl``): its first rows record the working
directory, then the turns: a TodoWrite to-do list, an edit of a file, a Bash call, and an assistant turn with its
token usage. The file's modification time is when it was last active.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path


def encode(path: Path | str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path).rstrip("\\/"))


def stamp(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def claude_session(home: Path, cwd: Path, sid: str, *, started: dt.datetime, last: dt.datetime,
                   touched: list[Path] | None = None, todos: list[tuple[str, str]] | None = None,
                   tokens: int = 120_000, model: str = "claude-test-model", title: str = "Add the loan form",
                   pending_tool: bool = False) -> Path:
    """One Claude Code session started in ``cwd``; returns its file."""
    folder = home / ".claude" / "projects" / encode(cwd)
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"type": "user", "cwd": str(cwd), "sessionId": sid, "timestamp": stamp(started), "gitBranch": "main",
             "message": {"role": "user", "content": "Start on the loan form"}}]
    at = started
    for t in todos and [todos] or []:
        at += dt.timedelta(minutes=1)
        rows.append({"type": "assistant", "timestamp": stamp(at), "cwd": str(cwd), "message": {"role": "assistant",
                     "content": [{"type": "tool_use", "id": "tu-todo", "name": "TodoWrite",
                                  "input": {"todos": [{"content": c, "status": s, "activeForm": c} for c, s in t]}}]}})
        rows.append({"type": "user", "timestamp": stamp(at), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu-todo", "content": "ok"}]}})
    for f in touched or []:
        at += dt.timedelta(minutes=1)
        rows.append({"type": "assistant", "timestamp": stamp(at), "cwd": str(cwd), "message": {"role": "assistant",
                     "content": [{"type": "tool_use", "id": "tu-edit", "name": "Edit",
                                  "input": {"file_path": str(f), "old_string": "a", "new_string": "b"}}]}})
        rows.append({"type": "user", "timestamp": stamp(at), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu-edit", "content": "ok"}]}})
    rows.append({"type": "assistant", "timestamp": stamp(last), "cwd": str(cwd), "message": {
        "role": "assistant", "model": model,
        "usage": {"input_tokens": 10, "cache_read_input_tokens": tokens - 1010, "cache_creation_input_tokens": 500,
                  "output_tokens": 500},
        "content": [{"type": "tool_use", "id": "tu-bash", "name": "Bash",
                     "input": {"command": "python -m unittest discover -s tests"}}]}})
    if not pending_tool:
        rows.append({"type": "user", "timestamp": stamp(last), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu-bash", "content": "OK"}]}})
    rows.append({"type": "ai-title", "aiTitle": title, "sessionId": sid})
    path = folder / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    os.utime(path, (last.timestamp(), last.timestamp()))
    return path


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
