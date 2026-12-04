"""Current work on the Board, read live (FR-OBD1-AC-6, sweep SW-board-2): an active coding-agent session is a card.

The organic board's cards come from the stored scan (kernel/project_scan.py). A Claude Code, Cursor or Codex session
that is working right now but never wrote a to-do list adds nothing to a scan, so the In progress column said 0 while
an agent worked. This module reads the sessions the Swarm reads (kernel/agent_sessions.py ``project_view``, cached)
when the Board is read, and makes ONE In progress card per active session the scan does not already hold through its
to-do list. The card claims no task status the records do not state: its own word is the session's recorded state,
"active session, no to-do list" (or "to-do list newer than the scan" when the session has open items the scan did
not see). It is never stored in a scan, and it goes away when the session stops being active (agent_sessions'
ACTIVE_S, 15 minutes). Reading writes nothing.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

from kernel import project_scan

KIND = "agent_session"
SAID = "an active coding-agent session on this machine (read live)"
CAP = 6
NO_LIST = "active session, no to-do list"
NEWER = "active session, to-do list newer than the scan"


def _sessions(project: Any) -> list[dict[str, Any]]:
    from kernel import agent_sessions

    try:
        return list(agent_sessions.project_view(project).get("sessions") or [])
    except (OSError, ValueError, RuntimeError, KeyError):
        return []


def _held(scanned: list[dict[str, Any]]) -> set[str]:
    """The sessions whose to-do list is already on the Board through the scan."""
    return {str(c.get("session")) for c in scanned
            if (c.get("source") or {}).get("kind") == "session_todo" and c.get("session")}


def _title(row: dict[str, Any]) -> str:
    said = str(row.get("title") or "").strip() or str(row.get("last_prompt") or "").strip()[:120]
    return said or f"Active {row.get('harness_label') or row.get('harness') or 'coding-agent'} session"


def _open_todos(row: dict[str, Any]) -> int:
    return sum(1 for t in row.get("todos") or [] if str((t or {}).get("status") or "") != "completed")


def card(row: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    """One active session as its In progress card."""
    sid = str(row.get("id") or "")
    root = str(row.get("folder") or "main")
    doing = row.get("now_doing") or {}
    at = row.get("last_active_at")
    return {"id": f"{KIND}-" + hashlib.sha1(sid.encode("utf-8")).hexdigest()[:12], "code": "",
            "title": _title(row)[:240], "column": "in_progress", "status": NEWER if _open_todos(row) else NO_LIST,
            "source": {"kind": KIND, "said": SAID, "root": root, "path": None, "line": None},
            "part": root, "at": at, "confidence": project_scan.confidence(at, now), "live": True,
            "session": sid, "harness": row.get("harness"), "harness_label": row.get("harness_label"),
            "branch": row.get("branch"),
            "doing": " ".join(str(x) for x in (doing.get("tool"), doing.get("target")) if x) or None}


def cards(project: Any, scanned: list[dict[str, Any]], now: dt.datetime) -> list[dict[str, Any]]:
    """The project's active sessions that put no card on the Board, one In progress card each, newest first."""
    held = _held(scanned)
    rows = [r for r in _sessions(project) if r.get("active") and str(r.get("id") or "") not in held]
    rows.sort(key=lambda r: str(r.get("last_active_at") or ""), reverse=True)
    return [card(r, now) for r in rows[:CAP]]


def find(project: Any, card_id: str) -> dict[str, Any] | None:
    """A live card by its id, for the drill drawer."""
    now = dt.datetime.now(dt.UTC)
    return next((c for c in cards(project, [], now) if c["id"] == card_id), None)


__all__ = ["CAP", "KIND", "NEWER", "NO_LIST", "cards", "find"]
