"""Set up an agent that cannot hear a nudge (FR-SWM2-AC-2): the steps from where it stands to hearing you live.

kernel/swarm_reach.py says how a nudge reaches a session (live, next session, when it reads, by copy, not at all).
``offer`` turns that into numbered steps, each with the action that does it, from the real state:

- **live**: nothing is needed;
- **next session**: start a new session in its folder; copy the message into this one now;
- **when it reads**: Claude Code with only Rihmasto's server, or Cursor without its hooks: Connect it (the swarm's
  fix, applied signed through ``POST /api/fixes/apply``); Codex, OpenCode and the Antigravity CLI hear no better
  than that, so nothing more is needed;
- **copy only**: Claude Code or Cursor: Connect it; Codex, OpenCode, the Antigravity CLI: Set it up (Rihmasto's
  server in its own user-level file, platform-wide), or copy that configuration yourself; and copy the message in now;
- a tool **not installed** here: install it on this computer;
- **out of reach** (the folder is on another computer): register that machine when it is not listed (the connect
  view's operation), and the exact command to run there; remote delivery is that machine's lane.

Each action names its control on the map. Reading only: nothing here writes.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

TOOL_OF = {"claude-code": "claude", "cursor": "cursor", "codex": "codex", "opencode": "opencode", "agy": "agy"}
WORDS = {"claude": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
         "agy": "Antigravity CLI"}
COPY_NOW = {"kind": "copy_message", "label": "Copy the message in now", "control": "swarm_nudge"}


def _fix_id(project: Any, tool: str) -> str | None:
    """The swarm's own Connect fix for this tool on the project, when one is offered now."""
    from kernel import scorecard_swarm, scorecard_swarm_more

    try:
        found = scorecard_swarm.provide(project.factory, project) + scorecard_swarm_more.provide(project.factory,
                                                                                                project)
    except (OSError, ValueError, KeyError):
        return None
    return next((f.id for f in found if f.kind == f"connect_{tool}"), None)


def _connect(project: Any, tool: str, folder: str | None) -> dict[str, Any]:
    word = WORDS[tool]
    label = f"Set up {word}" if tool in ("codex", "opencode", "agy") else f"Connect {word}"
    return {"kind": "connect", "tool": tool, "fix": _fix_id(project, tool), "folder": folder, "label": label,
            "control": "fixes_apply"}


def _away(project: Any, pid: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from kernel import machines, project_origin

    org: dict[str, Any] = {}
    with contextlib.suppress(OSError, ValueError, KeyError):
        org = project_origin.origin(project)
    host = str(org.get("host") or "")
    folder = str(org.get("path") or org.get("url") or "<its folder there>")
    actions: list[dict[str, Any]] = []
    steps = []
    if host and machines.resolve(project.factory, host) is None:
        actions.append({"kind": "register_machine", "label": f"Register {host}", "control": "connect_machine",
                        "op": "register_machine", "args": {"project": pid}})
        steps.append({"said": f"Register {host} as a machine, so Rihmasto can test it and carry asks there",
                      "done": False})
    cmd = f"rihmasto ide {pid} --connect claude --folder {folder} --person <you> --persona developer"
    actions.append({"kind": "copy_command", "label": "Copy the command for that machine", "text": cmd,
                    "control": "swarm_setup"})
    steps += [{"said": f"On the machine the folder is on, run: {cmd}", "done": False},
              {"said": "Remote delivery: see that machine's lane on the swarm (an ask waits there for its agent)",
               "done": False}]
    return steps, actions


def _copy_only(project: Any, tool: str, folder: str | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from kernel import ide_connect_tools
    from kernel.workspace import mcp_config

    word = WORDS[tool]
    if tool in ("claude", "cursor"):
        return ([{"said": f"Connect {word}" + (f" in {folder}" if folder else "") + ": Rihmasto's hooks and server, "
                          "written for you, signed", "done": False},
                 {"said": "Copy the message into the running session now", "done": False}],
                [_connect(project, tool, folder), COPY_NOW])
    server = mcp_config(project.factory, person="<you>", persona="developer")["mcpServers"]["rihma"]
    shown = ide_connect_tools.shown(tool)
    copy = {"kind": "copy_config", "label": f"Copy {shown}", "file": shown,
            "text": ide_connect_tools.text(tool, server), "control": "swarm_setup"}
    return ([{"said": f"Set up {word}: Rihmasto's server in {ide_connect_tools.shown(tool)} (platform-wide), or copy "
                      "the configuration in yourself; then it hears a nudge when it reads the agent channel",
              "done": False},
             {"said": "Copy the message in now", "done": False}],
            [_connect(project, tool, folder), copy, COPY_NOW])


def _steps(project: Any, tool: str, reach: dict[str, Any], folder: str | None
           ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    level = reach.get("level")
    if level == "next_session":
        return ([{"said": f"Start a new {WORDS[tool]} session in {folder or 'its folder'}: that one hears you live",
                  "done": False}, {"said": "Copy the message into this session now", "done": False}], [COPY_NOW])
    if level == "on_read":
        if tool in ("claude", "cursor"):
            return ([{"said": f"Connect {WORDS[tool]}" + (f" in {folder}" if folder else "") + " so it hears a nudge "
                              "live, not only when it reads", "done": False}], [_connect(project, tool, folder)])
        return [], []
    if level == "unreachable":
        return _away(project, project.pid)
    return _copy_only(project, tool, folder)


def offer(project: Any, to: str, session: str | None = None, *, home: Path | None = None) -> dict[str, Any]:
    """How the agent hears a nudge now, whether anything is needed, and the steps with their actions."""
    from kernel import agent_sessions, swarm, swarm_reach

    to = str(to or "claude-code")
    tool = TOOL_OF.get(to, "claude")
    found = agent_sessions.sessions(project, home=home)
    folder = next((f["path"] for f in found["folders"] if f["here"]), None)
    if tool in ("codex", "opencode", "agy") and not any(s["harness"] == to for s in found["sessions"]):
        # no session yet: how the tool itself hears you
        reach = swarm_reach._tool_level({"harness": to, "folder_path": folder}, home or agent_sessions.user_home())
        reach = reach | {"target": WORDS[tool]}
    else:
        reach = swarm.reach_for(project, to, session, home=home)
    steps, actions = ([], []) if reach.get("level") == "live" else _steps(project, tool, reach, folder)
    if not found["installed"].get(to, True) and reach.get("level") != "unreachable":
        steps.insert(0, {"said": f"Install {WORDS[tool]} on this computer", "done": False})
    needed = bool(steps)
    said = (f"{reach.get('target') or WORDS[tool]}: {reach['word']}. "
            + (f"To make it hear you: {steps[0]['said']}." if needed else "Nothing to set up: it hears you."))
    return {"to": to, "tool": tool, "level": reach["level"], "word": reach["word"], "tone": reach.get("tone"),
            "needed": needed, "steps": steps, "actions": actions, "said": said, "folder": folder}


__all__ = ["offer"]
