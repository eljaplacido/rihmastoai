"""The agent swarm's scorecard and fixes (FR-SWM1, on kernel/scorecard.py and kernel/fixes.py): can every coding
agent that works on a project hear a nudge, and did what was sent arrive?

Columns, for every project (Rihmasto's own records have none):

- **Claude Code** and **Cursor**: ok when the tool's sessions there hear a nudge live (or, for Cursor, when it reads
  the channel and ``.cursor/hooks.json`` is tracked by git so hooks cannot be added); needs a look when sessions were
  seen and cannot hear (the cell names how many and why); suggested when the tool is on this computer and none of its
  sessions ran in the project's folders yet (connect it before the next one); unavailable when the project's folders
  are not on this computer;
- **Nudges**: needs a look when a nudge waited past its stall time undelivered, else ok;
- **Hand-offs**: needs a look when a copied hand-off was not picked up by any agent, else ok.

The fixes are Connect it, for every project whose sessions cannot hear (P2) and for those where none ran yet (P3):
the cockpit's own ``ide_connect`` operation on the folder the sessions ran in, which writes the folder's
git-ignored ``.claude/settings.local.json`` and Claude Code's local MCP setting (or Cursor's own ``mcp.json``).
Applied from Rihma suggests, the swarm's Connect it, or Ask Rihma, signed once for every project it fits.
"""

from __future__ import annotations

from typing import Any

from kernel import agent_sessions, fixes, nudge, swarm, swarm_reach
from kernel.agent_sessions import plural
from kernel.scorecard import Cell, Column, Provider, href

PERSONAS = ("developer", "it", "ai_architect", "business_owner")
TOOLS = (("claude", "claude-code", "Claude Code"), ("cursor", "cursor", "Cursor"))


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []
    return [Column("claude", "Claude Code", "whether Claude Code sessions here hear a nudge", PERSONAS),
            Column("cursor", "Cursor", "whether Cursor here sees a nudge", ("developer", "it")),
            Column("nudges", "Nudges", "whether what people sent to agents was delivered", PERSONAS),
            Column("handoffs", "Hand-offs", "whether work handed to an agent was picked up", PERSONAS)]


def _where(project: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    found = agent_sessions.sessions(project)
    return [f for f in found["folders"] if f["here"]], found


def _absent(found: dict[str, Any], word: str) -> dict[str, Any]:
    away = next((f for f in found["folders"]), None)
    why = (f"its folder {away['path']} is not on this computer, so {word} there cannot be seen" if away else
           "no folder was recorded for it")
    return {"state": "unavailable", "sessions": [], "folder": None, "why": why}


def _cursor_hooks_tracked(folder: str) -> bool:
    from kernel import cursor_hooks

    return bool(folder) and cursor_hooks.path(folder).is_file() and cursor_hooks.tracked(folder)


def _judged(tool: str, word: str, mine: list[dict[str, Any]], folder: str, reach: dict[str, Any]) -> dict[str, Any]:
    good = reach["level"] == "live" or (tool == "cursor" and reach["level"] == "on_read"
                                        and _cursor_hooks_tracked(folder))
    if mine:
        state, why = ("ok" if good else "look"), (f"{plural(len(mine), word + ' session')} seen; the best "
                                                   f"{reach['word'].lower()}: {reach['said']}")
    else:
        state = "ok" if good else "suggested"
        why = f"no {word} session ran in its folders yet; " + (
            "it is connected" if good else f"connect it in {folder} so the first one hears you")
    return {"state": state, "sessions": mine, "folder": folder, "reach": reach, "why": why,
            "needs_connect": not good and (reach.get("fix") or {}).get("kind") == "connect"}


def tool_state(project: Any, tool: str) -> dict[str, Any]:
    """Where a tool stands on the project: its sessions, their best reach, the folder to connect, the state."""
    _, harness, word = next(t for t in TOOLS if t[0] == tool)
    here, found = _where(project)
    mine = [s for s in found["sessions"] if s["harness"] == harness]
    if not here:
        return _absent(found, word)
    if not found["installed"].get(harness) and not mine:
        return {"state": "na", "sessions": [], "folder": None, "why": f"{word} is not on this computer"}
    folder = (mine[0].get("folder_path") if mine else None) or here[0]["path"]
    reach = swarm_reach.best([swarm_reach.of_session(project, s) for s in mine]) or \
        swarm_reach.of_folder(project, tool, folder)
    return _judged(tool, word, mine, folder, reach)


def _tool_cell(project: Any, tool: str) -> Cell:
    st = tool_state(project, tool)
    label = {"ok": f"{len(st['sessions'])} hear you" if st["sessions"] else "connected",
             "look": f"{len(st['sessions'])} can't hear", "suggested": "connect it"}.get(st["state"], "")
    fix = None
    if st.get("needs_connect"):
        fix = f"swarm.connect-{tool}" + ("" if st["sessions"] else "-new")
    return Cell(st["state"], count=len(st["sessions"]) or None, label=label, why=st["why"],
                evidence_href=href(project.pid, "swarm"), fix=fix)


def cells(project: Any) -> dict[str, Cell]:
    out = {tool: _tool_cell(project, tool) for tool, _, _ in TOOLS}
    nudges = nudge.listed(project)
    stalled = [n for n in nudges if n["stalled"]]
    out["nudges"] = (Cell("look", count=len(stalled), label=f"{len(stalled)} not delivered",
                          why=f"{stalled[0]['id']} to {stalled[0]['target']} has waited {stalled[0]['waited_min']} "
                              "min undelivered", evidence_href=href(project.pid, "swarm"))
                     if stalled else
                     Cell("ok", count=len(nudges) or None, label=f"{len(nudges)} sent" if nudges else "none waiting",
                          why="every nudge sent was delivered or is still within its time" if nudges else
                          "no nudge has been sent to an agent here", evidence_href=href(project.pid, "swarm")))
    now = project.factory.clock.stamp()
    hands = swarm.handoffs(project, now)
    late = [h for h in hands if h.get("stalled")]
    out["handoffs"] = (Cell("look", count=len(late), label=f"{len(late)} not picked up", why=late[0]["stalled"]["why"],
                            evidence_href=href(project.pid, "swarm"))
                       if late else
                       Cell("ok", count=len(hands) or None, label=f"{len(hands)} followed" if hands else "none",
                            why="every hand-off was picked up, or is still within its time" if hands else
                            "no work has been handed to a coding agent here", evidence_href=href(project.pid, "swarm")))
    return out


PROVIDER = Provider(area="swarm", title="Agent swarm", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "swarm"), personas=PERSONAS)


# -- fixes ----------------------------------------------------------------------------------------------------------

def _writes(tool: str, folder: str) -> list[str]:
    if tool == "claude":
        return [f"{folder}/.claude/settings.local.json (Rihmasto's hooks; git ignores this file)",
                f"Claude Code's own local setting for {folder} (Rihmasto's server)"]
    return ["~/.cursor/mcp.json (Rihmasto's server, in your own Cursor settings)",
            f"{folder}/.cursor/hooks.json (kept out of git by .git/info/exclude)"]


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """Connect it, for the projects whose coding agents cannot hear a nudge (seen: P2) or have not run yet (P3)."""
    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    groups: dict[str, dict[str, Any]] = {}
    for p in projects:
        for tool, _, word in TOOLS:
            try:
                st = tool_state(p, tool)
            except (OSError, ValueError, KeyError):
                continue
            if not st.get("needs_connect") or not st.get("folder"):
                continue
            fid = f"swarm.connect-{tool}" + ("" if st["sessions"] else "-new")
            g = groups.setdefault(fid, {"tool": tool, "word": word, "seen": bool(st["sessions"]), "args": {},
                                        "writes": {}, "sessions": 0})
            g["args"][p.pid] = {"tool": tool, "folder": st["folder"]}
            g["writes"][p.pid] = _writes(tool, st["folder"])
            g["sessions"] += len(st["sessions"])
    out = []
    for fid, g in groups.items():
        n = len(g["args"])
        said = (f"{plural(g['sessions'], g['word'] + ' session')} on {plural(n, 'project')} cannot hear a nudge: a "
                "question sent to them waits until someone copies it in" if g["seen"] else
                f"{g['word']} is on this computer and not connected in {plural(n, 'project')}: its first session there "
                "would not hear a nudge")
        out.append(fixes.Fix(id=fid, area="swarm", kind=f"connect_{g['tool']}",
                             title=(f"Connect {g['word']} where its sessions cannot hear you" if g["seen"] else
                                    f"Connect {g['word']} before its first session"), op="ide_connect",
                             projects=list(g["args"]), args=g["args"], priority="P2" if g["seen"] else "P3",
                             cause=f"agent_unreachable_{g['tool']}", writes=g["writes"],
                             evidence={"said": said, "count": n, "href": "#/agents"}))
    return out


fixes.register("swarm", provide)

__all__ = ["PROVIDER", "cells", "columns", "provide", "tool_state"]
