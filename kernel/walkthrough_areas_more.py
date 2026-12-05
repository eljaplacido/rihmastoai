"""The area tours themselves (FR-WLK2-AC-1..3, kernel/walkthrough_areas.py): each stop read from the project's real
state, each fix a proposal confirmed and signed in the chat.

- **Connect your agents** (agents): which coding agents work on it and how far Rihmasto reaches them, then Nudge any
  agent, then the swarm's fix;
- **Read the automations** (automations): what runs where, a suggested automation to accept (proposed), a run traced;
- **What do the agents know?** (data): its sources and how fresh each is, then the data area's fix;
- **Why is Health red?** (health): its checks' causes, then the fix;
- **Explore your project as a map** (graph): the map's clusters, then its gaps and their fix;
- **Understand a project** (project): its scan (proposed when it was never scanned), the status strip, what the scan
  proposes, then the Board;
- **Where your users tell you things** (square): where its users are heard, then connecting a source.
"""

from __future__ import annotations

from typing import Any

from kernel import walkthrough as wk
from kernel.walkthrough_areas import AreaTour, Said, act, area_line, area_state, fix_stop, plural


def _look(area: str, what: str, route: str, control: str, lead: str) -> Any:
    def read(ctx: wk.Ctx, project: Any) -> Said:
        return {"text": f"{lead} {area_line(area_state(ctx.factory, area, project), what)}", "route": route,
                "control": control}
    return read


def _fix(area: str, what: str, route: str, control: str, fix_control: str = "fixes_apply") -> Any:
    def read(ctx: wk.Ctx, project: Any) -> Said:
        return fix_stop(ctx, project, area, what, route, control, fix_control=fix_control)
    return read


# -- agents ------------------------------------------------------------------------------------------------------

def _nudge(ctx: wk.Ctx, project: Any) -> Said:
    from kernel import swarm_reach

    try:
        conns = swarm_reach.connections(project)
    except (OSError, ValueError, KeyError):
        conns = {}
    said = (f"Live hooks reach the agents in {plural(len(conns), 'folder')} here. " if conns else
            "No coding agent is connected here yet: connect one first. ")
    return {"text": said + "Nudge any agent: say what to look at in your own words, and the nudge waits in its "
                           "mailbox, signed; you can take it back.", "route": "#/p/{pid}/swarm",
            "control": "swarm_nudge"}


class Agents(AreaTour):
    name, label, control, area = "agents", "Connect your agents", "walk_agents", "swarm"
    about = "which coding agents work on the project, how to connect them, and nudging any of them"
    intro = ("A tour of your coding agents in three stops. Each reads this project now; nothing changes until you "
             "confirm.")
    stops = (("connect", _look("swarm", "the agent swarm", "#/p/{pid}/swarm", "swarm_connect",
                               "Connect your agents: Claude Code, Codex or Cursor on this project, read through the "
                               "project's own hooks.")),
             ("nudge", _nudge),
             ("swarmfix", _fix("swarm", "the agent swarm", "#/p/{pid}/swarm", "swarm_nudge",
                               fix_control="swarm_connect")))


# -- automations ---------------------------------------------------------------------------------------------------

def _accept(ctx: wk.Ctx, project: Any) -> Said:
    from kernel.automation_suggest import scan

    rows = [s for s in scan(ctx.factory, project.pid).get("suggestions") or [] if s.get("state") == "offered"]
    if not rows:
        return {"text": "No suggested automation waits here: what it needs is set up, or dismissed.",
                "route": "#/p/{pid}/automations", "control": "automations_suggest"}
    first = rows[0]
    name = str(first.get("title") or first.get("name") or first.get("id"))
    prop, why = act(ctx.factory, project, ctx.persona, "accept_suggestion", {"suggestion": first["id"]},
                    f"Set up: {name}", [str(first.get("why") or first.get("about") or "")])
    text = (f"{plural(len(rows), 'suggested automation')} wait here; the first: {name}. "
            + ("Confirm sets it up, signed with your name." if prop else f"It is not yours to set up: {why}."))
    return {"text": text, "route": "#/p/{pid}/automations", "control": "automations_suggest_accept", "proposal": prop}


def _trace(ctx: wk.Ctx, project: Any) -> Said:
    runs = project.ledger().of_kind("automation_ran")
    said = (f"{plural(len(runs), 'automation run')} recorded here; the timeline opens each with its trace: what "
            "started it, what it did, and what came of it." if runs else
            "No automation has run here yet: once one runs, its trace opens from the timeline.")
    return {"text": said, "route": "#/p/{pid}/automations", "control": "automations_trace"}


class Automations(AreaTour):
    name, label, control, area = "automations", "Read the automations", "walk_automations", "automations"
    about = "what runs where against what it should, a suggested automation to accept, and a run traced"
    intro = "A tour of what runs on its own, in three stops. Nothing is set up until you confirm it."
    stops = (("matrix", _look("automations", "its automations", "#/p/{pid}/automations", "automations_map",
                              "Read the matrix: what runs where against what it should have.")),
             ("accept", _accept), ("trace", _trace))


# -- data -----------------------------------------------------------------------------------------------------------

def _know(ctx: wk.Ctx, project: Any) -> Said:
    from kernel import data_sources as ds

    rows = ds.sources(project)
    bad = [r for r in rows if r["state"] in ("look", "gap", "failing")]
    nm = [r for r in rows if r["state"] == "not_measured"]
    said = "; ".join(f"{r['plain'].lower()} {r['cell']}" for r in (bad or rows)[:4])
    text = (f"What the agents know comes from {plural(len(rows), 'source')}: {len(bad)} old or missing"
            + (f", {len(nm)} not measured" if nm else "") + f" ({said}).")
    return {"text": text, "route": "#/p/{pid}/context", "control": "data_sources"}


class Data(AreaTour):
    name, label, control, area = "data", "What do the agents know?", "walk_data", "data"
    about = "where the agents' knowledge of the project comes from, how fresh it is, and reading it again"
    intro = "A tour of what the agents know, in two stops. Nothing is read again until you confirm."
    stops = (("know", _know), ("datafix", _fix("data", "its data and context", "#/p/{pid}/context", "data_sources")))


# -- health ---------------------------------------------------------------------------------------------------------

class Health(AreaTour):
    name, label, control, area = "health", "Why is Health red?", "walk_health", "health"
    about = "each failing check's cause, whether it is real, and its one fix"
    intro = "A tour of Health in two stops: why it is red, then the fix. Nothing changes until you confirm."
    stops = (("causes", _look("health", "its Health checks", "#/p/{pid}/checks", "health_run",
                              "Each check says its cause: real, a person's look, or set-up Rihmasto could not "
                              "measure (never counted as failing).")),
             ("healthfix", _fix("health", "its Health checks", "#/p/{pid}/checks", "health_run")))


# -- graph ----------------------------------------------------------------------------------------------------------

class Graph(AreaTour):
    name, label, control, area = "graph", "Explore your project as a map", "walk_graph", "graph"
    about = "the project's knowledge graph: its clusters, then its gaps and their fix"
    intro = "A tour of the project as a map, in two stops. Grouping changes nothing; a fix waits on your confirm."
    stops = (("cluster", _look("graph", "its knowledge map", "#/p/{pid}/graph", "graph_cluster",
                               "Group the map into clusters: what belongs together, said in words.")),
             ("gaps", _fix("graph", "its knowledge map", "#/p/{pid}/graph", "graph_fix", fix_control="graph_fix")))


# -- project --------------------------------------------------------------------------------------------------------

def _scan(ctx: wk.Ctx, project: Any) -> Said:
    from kernel import project_scan

    doc = project_scan.latest(project)
    if doc is not None:
        return {"text": f"Scanned {str(doc.get('at') or '')[:10] or 'before'}: the scan reads its own plans, code and "
                        "records into the status strip and the Board.", "route": "#/p/{pid}/overview",
                "control": "project_scan"}
    prop, why = act(ctx.factory, project, ctx.persona, "scan_project", {}, "Scan the project",
                    ["reads its own files and records; writes only Rihmasto's own records"])
    return {"text": "It was never scanned: the scan reads its plans, code and records into the status strip and the "
                    "Board." + (" Confirm scans it now, signed." if prop else f" ({why})"),
            "route": "#/p/{pid}/overview", "control": "project_scan", "proposal": prop}


def _proposed(ctx: wk.Ctx, project: Any) -> Said:
    from kernel import scan_proposals

    sheet = scan_proposals.sheet(project)
    groups = sheet.get("groups") or []
    n = sum(len(g.get("items") or []) for g in groups)
    text = (f"The scan proposes {plural(n, 'item')} in {plural(len(groups), 'group')}: accept a group onto the "
            "Board, or dismiss it." if n else "Nothing the scan proposes waits on you: accepted, dismissed, or not "
                                               "scanned yet.")
    return {"text": text, "route": "#/p/{pid}/board", "control": "board_group"}


class ProjectTour(AreaTour):
    name, label, control, area = "project", "Understand a project", "walk_project", "status"
    about = "a project's scan, its status strip, what the scan proposes, and its Board"
    intro = "A tour of one project in four stops. Nothing is scanned or accepted until you confirm."
    stops = (("scan", _scan),
             ("strip", _look("status", "its status", "#/p/{pid}/overview", "next_step",
                             "Read the strip: where it stands, what it waits on, who can act.")),
             ("proposed", _proposed),
             ("board", _look("status", "its status", "#/p/{pid}/board", "board_group",
                             "The Board holds its own work, organically, from its records.")))


# -- square ---------------------------------------------------------------------------------------------------------

def _connect(ctx: wk.Ctx, project: Any) -> Said:
    from kernel import signal_sources

    try:
        got = signal_sources.sources(project)
    except (OSError, ValueError, KeyError):
        got = []
    n = len(got or [])
    return {"text": (f"{plural(n, 'place')} where its users talk {'is' if n == 1 else 'are'} read every morning. "
                     if n else "No place where its users talk is connected yet. ")
            + "Connect a source: name the address, and Rihmasto reads it on your confirm, signed.",
            "route": "#/square", "control": "signal_collect"}


class Square(AreaTour):
    name, label, control, area = "square", "Where your users tell you things", "walk_square", "signals"
    about = "where the project's users are heard, and connecting another place they talk"
    intro = "A tour of the Delivery square's signals, in two stops. Nothing is connected until you confirm."
    stops = (("coverage", _look("signals", "where its users are heard", "#/square", "square_coverage",
                                "Coverage: the places its users talk, heard or not.")),
             ("connect", _connect))


FLOWS: dict[str, AreaTour] = {f.name: f for f in (Agents(), Automations(), Data(), Health(), Graph(), ProjectTour(),
                                                   Square())}

__all__ = ["FLOWS"]
