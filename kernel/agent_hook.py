"""The hook that reaches a running coding-agent session (FR-SWM1): presence, and nudges put into the session.

Rihmasto's Connect (kernel/ide_connect.py) adds hooks to a Claude Code folder's own ``.claude/settings.local.json``
(git ignores it). Claude Code runs them on its events and passes the event as JSON on stdin (``session_id``,
``cwd``, ``hook_event_name``, ``stop_hook_active``...). The hook runs kernel/agent_hook_fast.py first, which reads
only the mailbox's small pending index and, when nothing waits, writes the session's presence beat and exits; only
when a nudge waits does it come here, where:

- **presence**: each session's last event is kept in the project's ``agent_presence/<session>.json`` (the tool, the
  event, when, its working directory): which session is alive, when it last acted, whether it waits on a person
  (``Notification``) or has stopped;
- **delivery**: the nudges for this session (or any session of its tool) are claimed (kernel/nudge.py ``claim``) and
  their text is given to the session in the event's own output: at ``SessionStart``, ``UserPromptSubmit`` and
  ``PostToolUse`` as ``hookSpecificOutput.additionalContext`` (the agent reads it with its next step); at ``Stop``
  as ``{"decision": "block", "reason": ...}`` so the agent takes it up before it stops, only when a nudge was
  claimed by this very call, so a stop is never held twice for one nudge and there is never a loop;
- **the Board** (kernel/board_hooks.py, FR-OBD1-AC-8): a starting session reads the project's open cards, and a
  session that ends starts a signed rescan in the background, each as the project's setting says.

A hook never stands in an agent's way: whatever fails here (an unknown project, a broken home) exits 0 and writes
one line to stderr.

A session a person paused (kernel/agent_hold.py) is stopped at its next tool call, tool result or prompt and left
alone at its stop (FR-SWM2-AC-10); Cursor's events are answered in Cursor's own shape (kernel/cursor_hooks.py,
FR-SWM2-AC-3).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

DELIVER = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "beforeSubmitPrompt", "stop")   # + Cursor's
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "Notification", "SessionEnd")
HOLD_AT = ("PreToolUse", "PostToolUse", "UserPromptSubmit")    # a paused session stops here (FR-SWM2-AC-10)
PRESENCE = "agent_presence"
BEAT_S = 60                  # a PostToolUse beat is written at most once a minute
ALWAYS = ("SessionStart", "Stop", "SessionEnd", "Notification", "UserPromptSubmit", "beforeSubmitPrompt", "stop")


def _stamp(epoch: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if epoch is None else epoch))


def presence_path(project_dir: str | Path, session: str) -> Path:
    safe = "".join(c for c in str(session or "unknown") if c.isalnum() or c == "-")[:64] or "unknown"
    return Path(project_dir) / PRESENCE / f"{safe}.json"


def beat(project_dir: str | Path, harness: str, session: str, event: str, payload: dict[str, Any],
         paused: bool = False) -> bool:
    """Keep the session's last event (at most once a minute for a tool call); True when it was written."""
    path = presence_path(project_dir, session)
    try:
        if event not in ALWAYS and path.is_file() and time.time() - path.stat().st_mtime < BEAT_S:
            return False
        old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        old = {}
    doc = {"harness": harness, "session": str(session or "")[:64], "event": event, "at": _stamp(),
           "first_at": old.get("first_at") or _stamp(), "cwd": str(payload.get("cwd") or "")[:400],
           "beats": int(old.get("beats") or 0) + 1,
           "waiting": event == "Notification", "ended": event == "SessionEnd", "paused": bool(paused)}
    if event == "Notification" and payload.get("message"):
        doc["note"] = str(payload["message"])[:140]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, path)
    return True


def read_presence(project: Any) -> dict[str, dict[str, Any]]:
    """Every session's last event as its hook kept it, by session id."""
    folder = project.path(PRESENCE)
    out: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return out
    for f in folder.glob("*.json"):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("session"):
            out[str(doc["session"])] = doc
    return out


def output(event: str, text: str | None, harness: str = "claude-code") -> dict[str, Any] | None:
    """The event's own answer carrying ``text`` (Claude Code's, or Cursor's: kernel/cursor_hooks.py), or None."""
    if not text:
        return None
    if harness == "cursor":
        from kernel import cursor_hooks

        return cursor_hooks.output(event, text)
    if event == "Stop":
        return {"decision": "block", "reason": text}
    if event in ("SessionStart", "UserPromptSubmit", "PostToolUse"):
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    return None


def handle(home: str | Path, pid: str, harness: str, event: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Record the beat, claim the nudges waiting for the session and say them in the event's output."""
    from kernel import nudge
    from kernel.store import Factory

    factory = Factory(home)
    project = factory.project(pid)
    session = str(payload.get("session_id") or payload.get("conversation_id") or "")   # Cursor: conversation_id
    if not payload.get("cwd") and payload.get("workspace_roots"):
        payload = payload | {"cwd": str(payload["workspace_roots"][0])}
    stopped = _held(project, harness, session, event, payload)
    if stopped is not None:
        return stopped or None
    beat(project.path("."), harness, session, event, payload)
    board = _board(project, event, payload)   # the Board's open cards at a start, a rescan at the end (FR-OBD1)
    if event not in DELIVER:
        return None
    claimed = nudge.claim(project, harness, session, event)
    if not claimed and not board:
        return None
    text = "\n\n".join([*([board] if board else []), *(nudge.delivered_text(project, n) for n in claimed)])
    return output(event, text, harness)


def _held(project: Any, harness: str, session: str, event: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """A paused session (kernel/agent_hold.py): its stop at the next step ({} at its own stop, never held again);
    None when it is not paused."""
    from kernel import agent_hold

    hold = agent_hold.held(project.path("."), session) if event in (*HOLD_AT, "Stop") else None
    if hold is None:
        return None
    beat(project.path("."), harness, session, event, payload, paused=True)
    if event not in HOLD_AT:
        return {}
    why = (f"Paused from Rihmasto by {hold.get('by') or 'a person'}"
           f"{': ' + hold['reason'] if hold.get('reason') else ''}. It resumes when they resume it.")
    out: dict[str, Any] = {"continue": False, "stopReason": why}
    if event == "PreToolUse":
        out["hookSpecificOutput"] = {"hookEventName": event, "permissionDecision": "deny",
                                     "permissionDecisionReason": why}
    return out


def _board(project: Any, event: str, payload: dict[str, Any]) -> str | None:
    """At SessionStart the Board's block (when the project's setting has it on); at SessionEnd the rescan started.
    Guarded: a board that cannot be read never stands in the session's way."""
    if event not in ("SessionStart", "SessionEnd"):
        return None
    from kernel import board_hooks

    try:
        if event == "SessionEnd":
            board_hooks.end(project, payload)
            return None
        if not board_hooks.setting(project)["inject_on_start"]:
            return None
        return board_hooks.start_text(project, str(payload.get("cwd") or ""))
    except Exception as exc:  # noqa: BLE001 - a hook never stands in the agent's way
        sys.stderr.write(f"rihmasto board hook: {type(exc).__name__}: {exc}"[:300] + "\n")
        return None


def main(argv: list[str] | None = None, stdin: Any = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="agent_hook")
    ap.add_argument("--home", required=True)
    ap.add_argument("--pid", required=True)
    ap.add_argument("--harness", default="claude-code")
    ap.add_argument("--event", required=True)
    a = ap.parse_args(argv)
    try:
        raw = (stdin or sys.stdin).read(1_000_000)
        payload = json.loads(raw) if raw.strip() else {}
        out = handle(a.home, a.pid, a.harness, a.event, payload if isinstance(payload, dict) else {})
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as exc:  # noqa: BLE001 - a hook never stands in the agent's way
        sys.stderr.write(f"rihmasto agent hook: {type(exc).__name__}: {exc}"[:300] + "\n")
    return 0


__all__ = ["DELIVER", "EVENTS", "beat", "handle", "main", "output", "presence_path", "read_presence"]
