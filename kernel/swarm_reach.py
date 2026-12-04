"""Whether a coding agent will hear a nudge, and when (FR-SWM1): each lane of the swarm says it honestly.

The owner's measured failure: questions sent to Claude Code on a project waited unseen while the session worked,
and the cockpit called it connected. Here each session (or each tool, when no session was seen) gets one level,
best first:

- ``live``: Rihmasto's live hooks are in the session's folder (kernel/ide_connect.py ``add_live_hooks``) and the
  session started after they were added, or its hook has been heard (kernel/agent_hook.py presence): a nudge reaches
  it at its next prompt, tool call or stop;
- ``next_session``: only the session-start hook is there, or the live hooks were added after this session started
  (Claude Code reads its hooks when a session starts): this session cannot hear, its next one will;
- ``on_read``: only Rihmasto's MCP server is set up (Cursor, Codex, a Claude Code folder without hooks): the agent
  sees a nudge when it reads the channel itself;
- ``by_ask``: a session on another machine (kernel/devlive.py): an ask to that agent on that machine waits in the agent
  channel until it is copied in or given a reply link;
- ``copy_only``: nothing of Rihmasto's is set up there: a nudge waits until someone copies it in;
- ``unreachable``: the folder is not on this computer (another machine, an origin over ssh).

Each level comes with a sentence and the fix that moves it up (Connect it, or copy the message in now). Reading only:
the folder's ``.claude/settings.local.json``, Claude Code's own ``~/.claude.json`` (its local MCP servers), Cursor's
``~/.cursor/mcp.json``, the ledger's ``ide_connected`` records and the presence the hooks keep.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from kernel import ide_connect
from kernel.local_agents import _norm

LEVELS: dict[str, dict[str, str]] = {
    "live": {"word": "Hears you live", "tone": "good",
             "said": "A nudge reaches it at its next prompt, tool call or stop."},
    "remote_live": {"word": "Hears you on its machine", "tone": "good",     # its remote hook pulls (FR-RMN1)
                    "said": "Its remote hook pulled lately: a nudge reaches it there at its next prompt, tool call or "
                            "stop."},
    "next_session": {"word": "Hears you next session", "tone": "warning",
                     "said": "This session cannot hear a nudge; a new session in its folder will."},
    "on_read": {"word": "Hears you when it reads", "tone": "warning",
                "said": "It sees a nudge only when it reads the agent channel itself."},
    "by_ask": {"word": "Reached by an ask", "tone": "warning",
               "said": "An ask waits for it in the agent channel: copy it into the session there, or give it a reply "
                       "link."},
    "copy_only": {"word": "Copy only", "tone": "serious",
                  "said": "Nothing of Rihmasto's is set up where it works: a nudge waits until it is copied in."},
    "unreachable": {"word": "Can't reach", "tone": "critical",
                    "said": "Its folder is not on this computer, so Rihmasto cannot see or reach it."},
}
ORDER = list(LEVELS)
NEEDED = {"UserPromptSubmit", "PostToolUse", "Stop"}
_json_cache: dict[str, tuple[float, Any]] = {}


def _read_json(path: Path) -> Any:
    """A JSON file, kept while its modification time stands (Claude Code's own file can be large)."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    hit = _json_cache.get(str(path))
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        doc = None
    _json_cache[str(path)] = (mtime, doc)
    return doc


def _iso(epoch: float | None) -> str | None:
    return dt.datetime.fromtimestamp(epoch, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if epoch else None


def folder_hooks(folder: str | Path, pid: str) -> dict[str, Any]:
    """Rihmasto's hooks for the project in a folder's local settings: the live events, the session-start section."""
    path = Path(folder) / ".claude" / "settings.local.json"
    doc = _read_json(path) or {}
    hooks = kept if isinstance(doc, dict) and isinstance(kept := doc.get("hooks"), dict) else {}
    starts = [str(h.get("command", "")) for e in hooks.get("SessionStart") or [] if isinstance(e, dict)
              for h in e.get("hooks", []) if isinstance(h, dict)]
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None
    return {"file": str(path), "live": ide_connect.live_events(Path(folder), pid),
            "section": any(f" ide {pid} --section" in c for c in starts), "changed_at": _iso(mtime)}


def claude_mcp(folder: str | Path, home: Path) -> bool:
    """Whether Claude Code has Rihmasto's MCP server for the folder (its local scope, in ~/.claude.json)."""
    doc = _read_json(home / ".claude.json")
    projects = kept if isinstance(doc, dict) and isinstance(kept := doc.get("projects"), dict) else {}
    want = _norm(folder)
    return any(_norm(k) == want and isinstance(v, dict) and "rihma" in (v.get("mcpServers") or {})
               for k, v in projects.items())


def cursor_mcp(home: Path) -> bool:
    doc = _read_json(home / ".cursor" / "mcp.json")
    return isinstance(doc, dict) and "rihma" in (doc.get("mcpServers") or {})


def connections(project: Any) -> dict[str, str]:
    """When live hooks were last added per folder (normalised), from the ledger's ide_connected records."""
    out: dict[str, str] = {}
    for rec in project.ledger().of_kind("ide_connected"):
        ev = rec.get("event") or {}
        pl = ev.get("payload") or {}
        if pl.get("folder") and (pl.get("live") or pl.get("level") == "live"):
            out[_norm(pl["folder"])] = str(ev.get("at") or "")
    return out


def _level(level: str, said: str | None = None, fix: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    info = LEVELS[level]
    return {"level": level, "word": info["word"], "tone": info["tone"], "said": said or info["said"], "fix": fix,
            **more}


TOOL_WORDS = {"claude": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
              "agy": "Antigravity CLI"}
TOOL_OF = {"claude-code": "claude", "cursor": "cursor", "codex": "codex", "opencode": "opencode", "agy": "agy"}


def connect_fix(tool: str, folder: str | None) -> dict[str, Any]:
    word = TOOL_WORDS.get(tool, tool)
    if tool in ("codex", "opencode", "agy"):      # its own user-level MCP file: platform-wide (FR-SWM2-AC-14)
        from kernel import ide_connect_tools

        return {"kind": "connect", "tool": tool, "folder": folder, "label": f"Set up {word}", "scope": "platform",
                "said": f"Set up {word}: Rihmasto's server in {ide_connect_tools.shown(tool)} (platform-wide), so it "
                        "hears a nudge when it reads the agent channel"}
    return {"kind": "connect", "tool": tool, "folder": folder, "label": "Connect it",
            "said": f"Connect {word} in {folder}" if folder else f"Connect {word}"}


COPY_FIX = {"kind": "copy", "label": "Copy for the agent", "said": "Copy the message into the running session now"}


def _claude_level(project: Any, s: dict[str, Any], presence: dict[str, Any], conns: dict[str, str],
                  home: Path) -> dict[str, Any]:
    folder = s.get("folder_path")
    if not folder or not Path(folder).is_dir():
        return _level("unreachable")
    hooks = folder_hooks(folder, project.pid)
    heard = presence.get(str(s.get("id") or ""))
    if set(hooks["live"]) >= NEEDED:
        added = conns.get(_norm(folder)) or hooks["changed_at"]
        started = str(s.get("started_at") or "")
        if heard:
            return _level("live", f"Rihmasto's hook last heard this session at {heard.get('at')} ({heard.get('event')}"
                                  "): a nudge reaches it at its next prompt, tool call or stop.", heard=heard)
        if started and added and started < added and s.get("id"):
            return _level("next_session", f"This session started {started[:16].replace('T', ' ')}, before the live "
                                          f"hooks were added ({added[:16].replace('T', ' ')}): Claude Code reads its "
                                          "hooks when a session starts, so this one hears you from its next session. "
                                          "Copy your message into it now.", COPY_FIX, predates=True)
        return _level("live")
    fix = connect_fix("claude", folder)
    if hooks["section"]:
        return _level("next_session", "Only the session-start hook is here: a session hears waiting questions when "
                                      "it starts, never while it works. Connect it again for live delivery.", fix)
    if claude_mcp(folder, home):
        return _level("on_read", None, fix)
    return _level("copy_only", None, fix)


def of_session(project: Any, s: dict[str, Any], *, presence: dict[str, Any] | None = None,
               conns: dict[str, str] | None = None, home: Path | None = None) -> dict[str, Any]:
    """The reach of one session (a row of kernel/agent_sessions.py), with Disconnect, its hold and whether it can be
    paused (kernel/swarm_disconnect.py)."""
    from kernel import swarm_disconnect
    from kernel.agent_sessions import user_home as agents_home

    user_home = home if home is not None else agents_home()
    return swarm_disconnect.extras(project, s, _of_session(project, s, presence=presence, conns=conns, home=user_home),
                                   user_home)


def _cursor_level(project: Any, s: dict[str, Any], presence: dict[str, Any], home: Path) -> dict[str, Any]:
    """Cursor: live when Rihmasto's hooks are in its folder (kernel/cursor_hooks.py), on read with only the server."""
    from kernel import cursor_hooks

    folder = s.get("folder_path")
    if folder and cursor_hooks.live(folder, project.pid):
        heard = presence.get(str(s.get("id") or ""))
        return _level("live", "Rihmasto's hooks are in its folder: a nudge reaches the conversation at its next "
                              "prompt or stop.", heard=heard)
    fix = connect_fix("cursor", folder)
    return _level("on_read", None, fix) if cursor_mcp(home) else _level("copy_only", None, fix)


def _tool_level(s: dict[str, Any], home: Path) -> dict[str, Any]:
    """Codex, OpenCode, the Antigravity CLI: on read with Rihmasto's server in their own file, else copy only."""
    from kernel import ide_connect_tools

    tool = TOOL_OF[str(s.get("harness"))]
    word = s.get("harness_label") or TOOL_WORDS[tool]
    if ide_connect_tools.has_rihma(tool, home):
        return _level("on_read", f"{word} has Rihmasto's server: it sees a nudge when it reads the agent channel "
                                 "(it takes no hook Rihmasto can install).", COPY_FIX)
    return _level("copy_only", f"{word} has no hook Rihmasto can install and no Rihmasto server yet: Set it up "
                               "(platform-wide), or copy the message in now.",
                  connect_fix(tool, s.get("folder_path")), also=COPY_FIX)


def _of_session(project: Any, s: dict[str, Any], *, presence: dict[str, Any] | None = None,
                conns: dict[str, str] | None = None, home: Path | None = None) -> dict[str, Any]:
    from kernel import agent_hook
    from kernel.agent_sessions import user_home as agents_home

    user_home = home if home is not None else agents_home()
    presence = agent_hook.read_presence(project) if presence is None else presence
    conns = connections(project) if conns is None else conns
    harness = s.get("harness")
    if s.get("machine") and not s.get("here"):     # a session on another machine (FR-DEV3): before any folder test
        pulled = __import__("kernel.nudge_pull", fromlist=["reach_of"]).reach_of(project.factory, s["machine"],
                                                                                 harness, pid=project.pid)   # RMN1
        if pulled and pulled["level"] == "remote_live":
            return _level("remote_live", pulled["said"], None, machine=s["machine"])
        return _level("by_ask", (pulled or {}).get("said"), (pulled or {}).get("fix") or {
            "kind": "ask", "label": "Ask the agent there", "machine": s["machine"], "to": harness})
    if harness == "claude-code":
        return _claude_level(project, s, presence, conns, user_home)
    if harness == "cursor":
        return _cursor_level(project, s, presence, user_home)
    if harness in ("codex", "opencode", "agy"):
        return _tool_level(s, user_home)
    return _level("copy_only", f"{s.get('harness_label') or harness} has no hook Rihmasto can install: copy the "
                               "message in, or ask it to read the agent channel.", COPY_FIX)


def of_folder(project: Any, tool: str, folder: str | None, *, home: Path | None = None) -> dict[str, Any]:
    """The reach a new session of a tool would have in a folder (a lane with no session seen)."""
    return of_session(project, {"harness": "claude-code" if tool == "claude" else tool, "folder_path": folder},
                      presence={}, conns={}, home=home)


def best(levels: list[dict[str, Any]]) -> dict[str, Any] | None:
    return min(levels, key=lambda r: ORDER.index(r["level"]), default=None)


__all__ = ["COPY_FIX", "LEVELS", "ORDER", "TOOL_OF", "TOOL_WORDS", "best", "claude_mcp", "connect_fix", "connections",
           "cursor_mcp", "folder_hooks", "of_folder", "of_session"]
