"""Rihmasto's live hooks in a Cursor project folder (FR-SWM2-AC-3): Cursor hears a nudge like Claude Code does.

Cursor reads a project's hooks from ``<folder>/.cursor/hooks.json``::

    {"version": 1, "hooks": {"beforeSubmitPrompt": [{"command": "..."}], "stop": [{"command": "..."}]}}

and runs each command on its event with the event as JSON on stdin (``conversation_id``, ``hook_event_name``,
``workspace_roots``...). Rihmasto adds one command per event in ``EVENTS``, the same fast path Claude Code's hooks
run (kernel/agent_hook_fast.py) with ``--harness cursor``, each marked with the project's id so a second Connect adds
nothing and ``remove`` takes only Rihmasto's own. The person's own entries stay.

The file is the person's, on this machine: when ``.cursor/hooks.json`` is tracked by the repository's git, nothing
is written (it would be committed) and that is said; otherwise its path goes into ``.git/info/exclude`` (local, never
committed). The schema was built to Cursor's hooks documentation as the item recorded it (version 1, these four event
names, ``followup_message`` at ``stop``); a delivery at ``beforeSubmitPrompt`` is a best effort, ``stop`` is the
reliable one.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

EVENTS = ("beforeSubmitPrompt", "afterFileEdit", "afterShellExecution", "stop")
NEEDED = {"beforeSubmitPrompt", "stop"}      # a nudge reaches the conversation live through these two
FILE = (".cursor", "hooks.json")
REL = "/".join(FILE)


class Tracked(Exception):
    """The hooks file is in the repository: writing it would put Rihmasto's command into a commit."""


def path(folder: str | Path) -> Path:
    return Path(folder).joinpath(*FILE)


def command(project: Any, event: str) -> str:
    """The fast hook with this Python, this home, the project's id, harness cursor and the event."""
    from kernel import ide_connect

    return ide_connect.live_command(project, event).replace("--harness claude-code", "--harness cursor")


def _ours(cmd: str, pid: str) -> bool:
    return "agent_hook_fast.py" in cmd and f"--pid {pid} " in cmd and "--harness cursor" in cmd


def _read(folder: str | Path) -> dict[str, Any]:
    try:
        doc = json.loads(path(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def tracked(folder: str | Path) -> bool:
    """Whether git tracks the hooks file in the folder (``git ls-files --error-unmatch``)."""
    try:
        done = subprocess.run(["git", "ls-files", "--error-unmatch", REL], cwd=str(folder), capture_output=True,
                              text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def _exclude(folder: Path) -> bool:
    """The hooks file in ``.git/info/exclude``, once; False when the folder is not a git working copy."""
    git = folder / ".git"
    if not git.is_dir():
        return False
    info = git / "info" / "exclude"
    try:
        have = info.read_text(encoding="utf-8") if info.is_file() else ""
    except OSError:
        return False
    if REL not in have.splitlines():
        info.parent.mkdir(parents=True, exist_ok=True)
        info.write_text(have + ("" if not have or have.endswith("\n") else "\n") + REL + "\n", encoding="utf-8")
    return True


def events(folder: str | Path, pid: str) -> list[str]:
    """The events whose Rihmasto hook for this project is in the folder's hooks file."""
    hooks = _read(folder).get("hooks")
    if not isinstance(hooks, dict):
        return []
    return [ev for ev, rows in hooks.items() if isinstance(rows, list) and any(
        isinstance(r, dict) and _ours(str(r.get("command", "")), pid) for r in rows)]


def add(folder: str | Path, project: Any) -> list[str]:
    """Add the live hooks for the project, keeping every other entry; the events added. Raises Tracked when git
    tracks the file (nothing is written then)."""
    where = Path(folder)
    if tracked(where):
        raise Tracked(f"{REL} is tracked by git in {where}: Rihmasto's hooks would be committed, so none were added. "
                      "Untrack it (or add them yourself) to let Cursor hear a nudge live")
    doc = _read(where)
    doc.setdefault("version", 1)
    hooks = doc.setdefault("hooks", {})
    added = []
    for ev in EVENTS:
        rows = hooks.setdefault(ev, [])
        if any(isinstance(r, dict) and _ours(str(r.get("command", "")), project.pid) for r in rows):
            continue
        rows.append({"command": command(project, ev)})
        added.append(ev)
    if added:
        target = path(where)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _exclude(where)
    return added


def remove(folder: str | Path, pid: str) -> int:
    """Remove only Rihmasto's hooks for the project; how many were taken. The person's own entries stay."""
    doc = _read(folder)
    hooks = doc.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for ev in list(hooks):
        rows = hooks[ev] if isinstance(hooks[ev], list) else []
        kept = [r for r in rows if not (isinstance(r, dict) and _ours(str(r.get("command", "")), pid))]
        removed += len(rows) - len(kept)
        if kept:
            hooks[ev] = kept
        else:
            hooks.pop(ev)
    if removed:
        path(folder).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return removed


def live(folder: str | Path, pid: str) -> bool:
    """Whether the folder's hooks let a nudge reach a Cursor conversation live."""
    return set(events(folder, pid)) >= NEEDED


def output(event: str, text: str) -> dict[str, Any] | None:
    """Cursor's own answer carrying ``text``: at ``stop`` a follow-up message (the documented, reliable delivery), at
    ``beforeSubmitPrompt`` the prompt goes on with the text as added context."""
    if event == "stop":
        return {"followup_message": text}
    if event == "beforeSubmitPrompt":
        return {"continue": True, "additional_context": text}
    return None


__all__ = ["EVENTS", "NEEDED", "Tracked", "add", "command", "events", "live", "output", "path", "remove", "tracked"]
