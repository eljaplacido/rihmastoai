"""What a Swarm lane's reach also carries (FR-SWM2): Disconnect, the pause on it, and whether it can be paused.

kernel/swarm_reach.py says whether a session hears a nudge. ``extras`` adds, in one place so swarm_reach gets one line:

- ``disconnect``, when the session hears because of Rihmasto's own entries: the connection item the Integrations view
  lists (kernel/connect_items.py ``agent:claude:<folder>``, ``agent:cursor:<folder>`` or ``agent:cursor``), so the
  Swarm's Disconnect calls the same signed ``POST /api/connect/disconnect`` (FR-SWM2-AC-3);
- ``held``, a pause a person put on the session (kernel/agent_hold.py: 'paused by X since T'), and ``pause``: whether
  this session can be paused from Rihmasto, or why not (a tool with no stopping hook; a folder whose hooks were added
  before the before-a-tool-call hook existed: Connect it again, its next session can) (FR-SWM2-AC-10).

Reading only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

HEARS = ("live", "next_session", "on_read")


def _item(project: Any, s: dict[str, Any], reach: dict[str, Any], home: Path | None) -> dict[str, Any] | None:
    from kernel import connect_items, cursor_hooks, ide_connect, swarm_reach

    folder = s.get("folder_path")
    harness = s.get("harness")
    if reach.get("level") not in HEARS:
        return None
    if harness == "claude-code" and folder and (ide_connect.live_events(Path(folder), project.pid)
                                                or reach.get("level") == "next_session"):
        return {"item": "agent:claude:" + connect_items.folder_key(str(folder)), "label": "Disconnect",
                "said": f"removes Rihmasto's hooks from {folder}/.claude/settings.local.json and its server from "
                        "Claude Code's local setting there; every other hook stays"}
    if harness == "cursor" and folder and cursor_hooks.events(folder, project.pid):
        return {"item": "agent:cursor:" + connect_items.folder_key(str(folder)), "label": "Disconnect",
                "said": f"removes Rihmasto's hooks from {cursor_hooks.path(folder)}; every other hook stays"}
    if harness == "cursor" and home is not None and swarm_reach.cursor_mcp(home):
        return {"item": connect_items.CURSOR_ID, "label": "Disconnect",
                "said": "removes the rihma server from your own Cursor settings; every other server stays"}
    return None


def _pause(project: Any, s: dict[str, Any]) -> dict[str, Any]:
    from kernel import agent_hold, ide_connect

    harness = str(s.get("harness") or "")
    refused = agent_hold.why_not(harness)
    if refused:
        return {"can": False, "said": refused}
    folder = s.get("folder_path")
    events = ide_connect.live_events(Path(folder), project.pid) if folder else []
    if "PreToolUse" in events:
        return {"can": True, "said": "it stops before its next tool call"}
    if events:
        return {"can": False, "said": "cannot be paused until Connect it again (its next session)"}
    return {"can": False, "said": "Rihmasto's hooks are not in its folder: Connect it, and its next session can be "
                                  "paused"}


def extras(project: Any, s: dict[str, Any], reach: dict[str, Any], home: Path | None = None) -> dict[str, Any]:
    """The reach with Disconnect, the hold, whether it can be paused and (ended) resumed headless, for a session row."""
    from kernel import agent_hold

    out = dict(reach)
    try:
        got = _item(project, s, reach, home)
    except (OSError, ValueError):
        got = None
    if got:
        out["disconnect"] = got
    if s.get("id"):
        held = agent_hold.of_session(project, str(s.get("harness") or ""), str(s["id"]))
        if held:
            out["held"] = held
        out["pause"] = _pause(project, s)
        if not s.get("active"):          # an ended session: can it be resumed headless here (FR-SWM2-AC-13)
            from kernel import session_resume

            out["resume"] = session_resume.offer(s)
    return out


__all__ = ["HEARS", "extras"]
