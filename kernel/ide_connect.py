"""Connect a coding agent in a project's own folder to Rihmasto, done for the person who asks (FR-IDE2).

    rihmasto ide <pid> --connect claude [--folder DIR] --person NAME --persona developer

`kernel/ide.py` prints what to paste; this does it, when a person asks (the cockpit's Connect button, Ask Rihma
"connect Claude Code here", or the command line). For Claude Code it does two things, both kept out of the
repository's committed files:

- Rihmasto's MCP server for that folder, at Claude Code's **local** scope (`claude mcp add --scope local`: kept in
  the person's own Claude settings, never in `.mcp.json`), so the agent reads the contract, the channel and what
  waits on a decision, and answers there;
- a session-start hook in the folder's `.claude/settings.local.json` (Claude Code's own per-machine file, which
  git ignores) that prints `rihmasto ide <pid> --section`, so every new session starts knowing the contract, the
  open decisions and the questions asked of it. The file's other hooks and settings are kept;
- the live delivery hooks (FR-SWM1, ``level="live"``, the default): on the session's start, each prompt, each tool
  call, each stop, each notice and its end, kernel/agent_hook_fast.py keeps the session's presence and puts the
  nudges a person sent it (kernel/nudge.py) into the running session. Each is marked with the project's id, so a
  second Connect adds nothing and ``disconnect`` removes only Rihmasto's own.

For Cursor it adds the `rihma` server to the person's own `~/.cursor/mcp.json` (the server is the factory's,
not one project's) and, live, Rihmasto's hooks in the folder's `.cursor/hooks.json` (kernel/cursor_hooks.py). Codex,
OpenCode and the Antigravity CLI get the server in their own user-level file (kernel/ide_connect_tools.py).
Nothing is written when the folder is not on this machine, or for a tool that is not
installed; what was done, and what was not and why, is said and recorded in the project's ledger.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

TOOLS = ("claude", "cursor", "codex", "opencode", "agy")     # the last three: kernel/ide_connect_tools.py
LEVELS = ("live", "section")
LIVE_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "Notification", "SessionEnd")
LIVE_MARK = "agent_hook_fast.py"
HOOK_TIMEOUT = 10


def folder_of(project: Any, folder: str | None = None) -> Path | None:
    """The folder the person works in: the one named, else the project's upstream, else an attached repository."""
    named = folder or project.meta.get("upstream") or (project.meta.get("attached") or {}).get("repo")
    path = Path(str(named)).expanduser() if named else None
    return path if path is not None and path.is_dir() else None


def _shim(project: Any) -> str:
    import os

    from kernel.console_term import cli_shim

    shim = cli_shim(project.factory.home) / ("rihmasto.cmd" if os.name == "nt" else "rihmasto")
    return shim.as_posix()     # forward slashes: Claude Code runs hooks in a POSIX shell on Windows too


def _hook_command(project: Any) -> str:
    return f'"{_shim(project)}" ide {project.pid} --section'


def _keep_local(folder: Path) -> None:
    """The settings file in the working copy's own ``.git/info/exclude``, once: it names this machine's Python
    and home, so a ``git add -A`` must not pick it up. Claude Code ignores the file it makes itself; one made
    here is not ignored until this says so. Nothing when the folder is not a git working copy."""
    rel = ".claude/settings.local.json"
    info = folder / ".git" / "info" / "exclude"
    if not (folder / ".git").is_dir():
        return
    try:
        have = info.read_text(encoding="utf-8") if info.is_file() else ""
        if rel not in have.splitlines():
            info.parent.mkdir(parents=True, exist_ok=True)
            info.write_text(have + ("" if not have or have.endswith("\n") else "\n") + rel + "\n",
                            encoding="utf-8", newline="\n")
    except OSError:
        return


def add_hook(folder: Path, command: str, pid: str) -> bool:
    """Add the session-start hook to the folder's .claude/settings.local.json, keeping everything else; True when
    it was added, False when this project's hook was there already."""
    path = folder / ".claude" / "settings.local.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    starts = data.setdefault("hooks", {}).setdefault("SessionStart", [])
    mark = f" ide {pid} --section"
    if any(mark in str(h.get("command", "")) for entry in starts for h in entry.get("hooks", [])):
        return False
    starts.append({"hooks": [{"type": "command", "command": command}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _keep_local(folder)
    return True


def live_command(project: Any, event: str) -> str:
    """The command a live hook runs: the fast path, with this Python, this home and the project's id."""
    import sys

    script = (Path(__file__).resolve().parent / "agent_hook_fast.py").as_posix()
    home = Path(project.factory.home).resolve().as_posix()
    return (f'"{Path(sys.executable).as_posix()}" -I "{script}" --home "{home}" --pid {project.pid} '
            f"--harness claude-code --event {event}")


def _ours(command: str, pid: str) -> bool:
    return LIVE_MARK in command and f"--pid {pid} " in command


def _settings(folder: Path) -> tuple[Path, dict[str, Any]]:
    path = folder / ".claude" / "settings.local.json"
    return path, (json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {})


def add_live_hooks(folder: Path, project: Any) -> list[str]:
    """Add the live delivery hooks to the folder's .claude/settings.local.json, keeping every other hook; the events
    added (none when they were there already)."""
    path, data = _settings(folder)
    hooks = data.setdefault("hooks", {})
    added = []
    for event in LIVE_EVENTS:
        entries = hooks.setdefault(event, [])
        if any(_ours(str(h.get("command", "")), project.pid) for e in entries for h in e.get("hooks", [])):
            continue
        entries.append({"hooks": [{"type": "command", "command": live_command(project, event),
                                   "timeout": HOOK_TIMEOUT}]})
        added.append(event)
    if added:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _keep_local(folder)
    return added


def live_events(folder: Path, pid: str) -> list[str]:
    """The events whose live delivery hook for this project is in the folder's local settings."""
    try:
        _, data = _settings(folder)
    except (OSError, ValueError):
        return []
    hooks = kept if isinstance(kept := data.get("hooks"), dict) else {}
    return [ev for ev, entries in hooks.items() if isinstance(entries, list) and any(
        _ours(str(h.get("command", "")), pid) for e in entries if isinstance(e, dict)
        for h in e.get("hooks", []) if isinstance(h, dict))]


def disconnect(project: Any, *, person: str, persona: str, folder: str | None = None) -> dict[str, Any]:
    """Remove only Rihmasto's hooks for this project from the folder's local settings; every other hook stays."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a person disconnects their own tools")
    where = folder_of(project, folder)
    if where is None:
        raise ValueError("the project's folder is not on this machine: name it with --folder")
    path, data = _settings(where)
    hooks = data.get("hooks") or {}
    removed = 0
    section = f" ide {project.pid} --section"
    for event in list(hooks):
        kept = []
        for e in hooks[event]:
            inner = [h for h in e.get("hooks", []) if not (_ours(str(h.get("command", "")), project.pid)
                                                         or section in str(h.get("command", "")))]
            removed += len(e.get("hooks", [])) - len(inner)
            if inner:
                kept.append(e | {"hooks": inner})
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event)
    if removed:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    from kernel import cursor_hooks

    cursor = cursor_hooks.remove(where, project.pid)    # Cursor's hooks in the folder too (FR-SWM2-AC-3)
    project.log("ide_disconnected", {"folder": str(where), "removed": removed + cursor, "person": person.strip(),
                                     "persona": persona})
    return {"folder": str(where), "removed": removed + cursor, "cursor_hooks": cursor}


def _claude(folder: Path, server: dict[str, Any], run: Callable[..., Any], which: Callable[[str], str | None]
            ) -> str:
    exe = which("claude")
    if not exe:
        return "Claude Code is not installed on this machine (no `claude` on PATH)"
    listed = run([exe, "mcp", "get", "rihma"], cwd=folder, capture_output=True, text=True, timeout=60)
    if listed.returncode == 0:
        return "already connected"
    added = run([exe, "mcp", "add", "rihma", "--scope", "local", "--", server["command"], *server["args"]],
                cwd=folder, capture_output=True, text=True, timeout=60)
    return "connected" if added.returncode == 0 else f"not connected: {(added.stderr or added.stdout).strip()[:200]}"


def _cursor(server: dict[str, Any], home: Path) -> str:
    path = home / ".cursor" / "mcp.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    servers = data.setdefault("mcpServers", {})
    if "rihma" in servers:
        return "already connected"
    servers["rihma"] = {k: v for k, v in server.items() if k != "type"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return "connected"


def _cursor_live(where: Path, project: Any) -> list[str] | str:
    """Cursor's live hooks in the folder (kernel/cursor_hooks.py); why not, when git tracks its hooks file."""
    from kernel import cursor_hooks

    try:
        return cursor_hooks.add(where, project)
    except cursor_hooks.Tracked as exc:
        return f"not added: {exc}"


def _tool(project: Any, tool: str, server: dict[str, Any], out: dict[str, Any], home: Path, person: str,
          persona: str) -> dict[str, Any]:
    """Codex, OpenCode or the Antigravity CLI: Rihmasto's server in the tool's own file, ledgered as a connect."""
    from kernel import ide_connect_tools as tools

    out |= {"mcp": tools.add_rihma(tool, server, home), "file": tools.shown(tool), "scope": "platform",
            "next": tools.next_step(tool)}
    project.log("ide_connected", {"tool": tool, "folder": out["folder"], "mcp": out["mcp"], "file": out["file"],
                                  "person": person.strip(), "persona": persona})
    return out


def _find(name: str) -> str | None:
    return shutil.which(name)


def connect(project: Any, *, tool: str, person: str, persona: str, folder: str | None = None,
            run: Callable[..., Any] = subprocess.run, which: Callable[[str], str | None] | None = None,
            user_home: Path | None = None, level: str = "live") -> dict[str, Any]:
    """Connect `tool` (claude, cursor, codex, opencode or agy) in the project's folder to Rihmasto, signed by
    `person`; at level live (the default) a Claude Code or Cursor folder also gets the hooks that put nudges into its
    running sessions. Codex, OpenCode and the Antigravity CLI get Rihmasto's server in their own user-level file."""
    from kernel.workspace import mcp_config

    which = which or _find
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a person connects their own tools")
    if tool not in TOOLS:
        raise ValueError(f"tool must be one of {', '.join(TOOLS)}")
    if level not in LEVELS:
        raise ValueError(f"level must be one of {', '.join(LEVELS)}")
    where = folder_of(project, folder)
    if where is None:
        raise ValueError("the project's folder is not on this machine: name it with --folder")
    server = mcp_config(project.factory, person=person, persona=persona)["mcpServers"]["rihma"]
    out: dict[str, Any] = {"tool": tool, "folder": str(where)}
    from kernel.agent_sessions import user_home as agents_home  # RIHMA_AGENTS_HOME, else the person's home

    if tool in ("codex", "opencode", "agy"):
        return _tool(project, tool, server, out, user_home or agents_home(), person, persona)
    if tool == "claude":
        out["mcp"] = _claude(where, server, run, which)
        out["hook"] = "added" if add_hook(where, _hook_command(project), project.pid) else "already there"
        if level == "live":
            out["live"] = add_live_hooks(where, project)
    else:
        out["mcp"] = _cursor(server, user_home or agents_home())
        if level == "live":
            out["live"] = _cursor_live(where, project)
    __import__("kernel.path_guard_enforce", fromlist=["x"]).write_cache(project)   # the guard's folders (FR-PTH1)
    out["next"] = ("Start a new Claude Code session in that folder: it starts knowing the contract, the open "
                   "decisions and the questions asked of it, and can answer in the channel. From that session on, "
                   "a nudge reaches it at its next prompt, tool call or stop; a session already running started "
                   "before this, so it hears you from its next session."
                   if tool == "claude" else "Restart Cursor: the rihma server is in its MCP list"
                   + (", and its hooks in the folder put a nudge into a conversation at its next prompt or stop."
                      if isinstance(out.get("live"), list) else "."))
    project.log("ide_connected", {"tool": tool, "folder": str(where), "mcp": out["mcp"],
                                  "hook": out.get("hook"), "live": out.get("live"), "level": level,
                                  "person": person.strip(), "persona": persona})
    return out


__all__ = ["LIVE_EVENTS", "add_hook", "add_live_hooks", "connect", "disconnect", "folder_of", "live_command",
           "live_events"]
