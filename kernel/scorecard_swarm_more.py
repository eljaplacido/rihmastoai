"""The agent swarm's scorecard, across projects (FR-SWM2-AC-8, FR-SWM2-AC-14): who works now, what is stuck, what it
costs, where it runs, and every coding agent on this computer, not only Claude Code and Cursor.

kernel/scorecard_swarm.py measures Claude Code, Cursor, nudges and hand-offs. This module is the swarm area's provider
(kernel/scorecard.py ``AREAS``) and adds to those columns:

- **Codex, OpenCode, Antigravity CLI**: shown when the tool is on this computer or seen in the project's sessions. Ok
  when Rihmasto's server is in the tool's own file (it hears a nudge when it reads the channel); needs a look when its
  sessions cannot hear; suggested before its first session; not applicable when the tool is not here. The fix is
  ``swarm.connect-<tool>`` (Set it up: kernel/ide_connect_tools.py, platform-wide, signed);
- **Working now**: the sessions active now; unavailable when the project's folders are not on this computer;
- **Stuck**: the swarm's own stuck list over 24 hours (kernel/swarm.py, read at most once a minute per project),
  needs a look with the first one said; an archived project is not applicable;
- **Cost today**: what Rihma's model runs on the project cost today, said in dollars; runs with tokens and no price
  are not measured, with why (never 0); not applicable with no run and no session today. A coding agent's own
  subscription or API spend is its tool's, not read here, and is said so;
- **Where**: this computer (with how many folders), or the machine a folder is on (unavailable from here, with the
  project's connect view as its evidence).

Each cell leads to the project's swarm (its first stuck lane, when there is one). Reading only.
"""

from __future__ import annotations

import time
from typing import Any

from kernel import agent_sessions, fixes, scorecard_swarm
from kernel.agent_sessions import plural
from kernel.scorecard import Cell, Column, Provider, href

MORE_TOOLS = (("codex", "codex", "Codex"), ("opencode", "opencode", "OpenCode"), ("agy", "agy", "Antigravity CLI"))
STUCK_S = 60
_stuck_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def _found(project: Any) -> dict[str, Any]:
    return agent_sessions.sessions(project)


def _shown_tools(found: dict[str, Any]) -> list[tuple[str, str, str]]:
    seen = {s["harness"] for s in found["sessions"]}
    return [t for t in MORE_TOOLS if found["installed"].get(t[1]) or t[1] in seen]


def columns(project: Any) -> list[Column]:
    base = scorecard_swarm.columns(project)
    if not base:
        return []
    found = _found(project)
    tools = [Column(tool, word, f"whether {word} here sees a nudge", ("developer", "it")) for tool, _, word in
             _shown_tools(found)]
    return base[:2] + tools + base[2:] + [
        Column("active", "Working now", "the coding agent sessions active now", scorecard_swarm.PERSONAS),
        Column("stuck", "Stuck", "what on the swarm waits for a person", scorecard_swarm.PERSONAS),
        Column("cost", "Cost today", "what the project's agents cost today", ("ai_architect", "business_owner",
                                                                                "developer")),
        Column("machine", "Where", "where the project's agents run", ("it", "developer"))]


def _tool_cell(project: Any, tool: str, harness: str, word: str, found: dict[str, Any]) -> Cell:
    from kernel import ide_connect_tools

    here = [f for f in found["folders"] if f["here"]]
    mine = [s for s in found["sessions"] if s["harness"] == harness]
    link = href(project.pid, "swarm")
    if not here:
        return Cell("unavailable", why=f"the project's folders are not on this computer, so {word} there cannot be "
                                        "seen", evidence_href=link)
    if not found["installed"].get(harness) and not mine:
        return Cell("na", why=f"{word} is not on this computer")
    if ide_connect_tools.has_rihma(tool, agent_sessions.user_home()):
        return Cell("ok", count=len(mine) or None, label="hears when it reads",
                    why=f"Rihmasto's server is in {ide_connect_tools.shown(tool)}: it sees a nudge when it reads the "
                        "agent channel", evidence_href=link)
    fid = f"swarm.connect-{tool}" + ("" if mine else "-new")
    if mine:
        return Cell("look", count=len(mine), label=f"{len(mine)} can't hear",
                    why=f"{plural(len(mine), word + ' session')} seen; none hears a nudge: Set it up "
                        f"({ide_connect_tools.shown(tool)}, platform-wide)", evidence_href=link, fix=fid)
    return Cell("suggested", label="set it up", why=f"{word} is on this computer and has no Rihmasto server: set it up "
                                                    "so its first session hears you", evidence_href=link, fix=fid)


def _active(project: Any, found: dict[str, Any]) -> Cell:
    link = href(project.pid, "swarm")
    if not any(f["here"] for f in found["folders"]) and not any(s.get("machine") for s in found["sessions"]):
        return Cell("unavailable", why="the project's folders are not on this computer: its agents cannot be seen "
                                       "from here", evidence_href=link)
    n = sum(1 for s in found["sessions"] if s.get("active"))
    last = next((s.get("last_active_at") for s in found["sessions"]), None)
    return Cell("ok", count=n, label=f"{n} working now" if n else "none now",
                why=(f"{plural(n, 'session')} active now" if n else
                     f"no session is active now; the last one at {str(last)[:16].replace('T', ' ')}" if last else
                     "no coding agent session has been seen here"), evidence_href=link)


def stuck_now(project: Any) -> list[dict[str, Any]]:
    """The swarm's stuck list (24 hours), read at most once a minute per project."""
    from kernel import swarm

    hit = _stuck_cache.get(project.pid)
    if hit and time.time() - hit[0] < STUCK_S:
        return hit[1]
    got = list(swarm.view(project, "24h")["stuck"])
    _stuck_cache[project.pid] = (time.time(), got)
    return got


def _stuck(project: Any, found: dict[str, Any]) -> Cell:
    if project.meta.get("archived"):
        return Cell("na", why="the project is archived: nothing on it waits for a person but restoring it")
    if not any(f["here"] for f in found["folders"]):
        return Cell("unavailable", why="the project's folders are not on this computer", evidence_href=href(
            project.pid, "swarm"))
    got = stuck_now(project)
    if not got:
        return Cell("ok", label="nothing stuck", why="nothing on the swarm waits for a person",
                    evidence_href=href(project.pid, "swarm"))
    return Cell("look", count=len(got), label=f"{len(got)} stuck", why=str(got[0].get("said") or "")[:280],
                evidence_href=href(project.pid, "swarm", str(got[0].get("lane") or "") or None))


def _runs_today(project: Any) -> tuple[float, int, int]:
    """Rihma's model runs on the project today: (dollars priced, runs, runs with tokens and no price)."""
    today = str(project.factory.clock.stamp())[:10]
    total, runs, unpriced = 0.0, 0, 0
    for rec in project.ledger().of_kind("model_run"):
        ev = rec.get("event") or {}
        if not str(ev.get("at") or "").startswith(today):
            continue
        pl = ev.get("payload") or {}
        runs += 1
        cost: dict[str, Any] = pl["cost"] if isinstance(pl.get("cost"), dict) else {}
        amount = pl.get("cost_usd") if isinstance(pl.get("cost_usd"), (int, float)) else (
            cost.get("amount") if cost.get("measured") else None)
        if isinstance(amount, (int, float)):
            total += float(amount)
        elif (pl.get("tokens") or {}).get("in") is not None:
            unpriced += 1
    return total, runs, unpriced


def _cost(project: Any, found: dict[str, Any]) -> Cell:
    total, runs, unpriced = _runs_today(project)
    today = str(project.factory.clock.stamp())[:10]
    sessions = [s for s in found["sessions"] if str(s.get("last_active_at") or "").startswith(today)]
    link = href(project.pid, "swarm")
    tail = (f"; {plural(len(sessions), 'coding agent session')} today, their own spend is their tool's and not read "
            "here") if sessions else ""
    if unpriced:
        return Cell("not_measured", label="not priced",
                    why=f"{plural(unpriced, 'run')} of Rihma's today had tokens and no price: set the model's price "
                        "on Agent operations" + tail, evidence_href=link)
    if not runs and not sessions:
        return Cell("na", why="no agent ran on the project today")
    return Cell("ok", label=f"${total:.2f} today", why=f"{plural(runs, 'model run')} of Rihma's today cost "
                                                        f"${total:.2f}" + tail, evidence_href=link)


def _machine(project: Any, found: dict[str, Any]) -> Cell:
    here = [f for f in found["folders"] if f["here"]]
    if here:
        return Cell("ok", count=len(here), label="this computer",
                    why=f"its agents work in {plural(len(here), 'folder')} on this computer",
                    evidence_href=href(project.pid, "swarm"))
    where, registered = _away(project, found)
    state = "look" if registered else "unavailable"     # a machine registered but not reached from here: look
    return Cell(state, label=str(where)[:40], why=f"its folder is on {where}: its agents cannot be seen from here",
                evidence_href=href(project.pid, "itdata"))


def _away(project: Any, found: dict[str, Any]) -> tuple[str, bool]:
    """The machine the project's folder is on (its folder's, else its origin's), and whether it is registered."""
    from kernel import project_origin

    away = next((f for f in found["folders"]), None) or {}
    if away.get("machine"):
        return str(away["machine"]), True
    try:
        org = project_origin.origin(project)
    except (OSError, ValueError, KeyError):
        org = {}
    name = org.get("machine") or org.get("host") or away.get("path") or "another machine"
    return str(name), bool(org.get("registered") or org.get("machine"))


def cells(project: Any) -> dict[str, Cell]:
    out = scorecard_swarm.cells(project)
    found = _found(project)
    for tool, harness, word in _shown_tools(found):
        out[tool] = _tool_cell(project, tool, harness, word, found)
    out |= {"active": _active(project, found), "stuck": _stuck(project, found), "cost": _cost(project, found),
            "machine": _machine(project, found)}
    return out


PROVIDER = Provider(area="swarm", title="Agent swarm", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "swarm"), personas=scorecard_swarm.PERSONAS)


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """Set it up for Codex, OpenCode and the Antigravity CLI, where it fits (the swarm's fixes, FR-SWM2-AC-14)."""
    from kernel import ide_connect_tools

    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    groups: dict[str, dict[str, Any]] = {}
    for p in projects:
        try:
            found = _found(p)
            here = [f for f in found["folders"] if f["here"]]
            got = [(t, _tool_cell(p, t, h, w, found)) for t, h, w in _shown_tools(found)] if here else []
        except (OSError, ValueError, KeyError):
            continue
        for tool, cell in got:
            if not cell.fix:
                continue
            g = groups.setdefault(cell.fix, {"tool": tool, "args": {}, "writes": {}})
            g["args"][p.pid] = {"tool": tool, "folder": here[0]["path"]}
            g["writes"][p.pid] = [f"{ide_connect_tools.shown(tool)} (Rihmasto's server, in your own "
                                  f"{ide_connect_tools.WORDS[tool]} settings: platform-wide)"]
    return [fixes.Fix(id=fid, area="swarm", kind=f"connect_{g['tool']}",
                      title=f"Set up {ide_connect_tools.WORDS[g['tool']]} so it hears a nudge", op="ide_connect",
                      projects=list(g["args"]), args=g["args"], priority="P2" if not fid.endswith("-new") else "P3",
                      cause=f"agent_unreachable_{g['tool']}", writes=g["writes"],
                      evidence={"said": f"{ide_connect_tools.WORDS[g['tool']]} has no Rihmasto server: a nudge to it "
                                        "waits until someone copies it in", "count": len(g["args"]),
                                "href": "#/agents"})
            for fid, g in groups.items()]


fixes.register("swarm_tools", provide)

__all__ = ["MORE_TOOLS", "PROVIDER", "cells", "columns", "provide", "stuck_now"]
