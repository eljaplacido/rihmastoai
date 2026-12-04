"""Ask Rihma what depends on a record, or what it rests on, from the Knowledge graph (FR-GRV2-AC-11, M-230).

"What depends on R-1?", "what rests on rule:ford.cross?", "what breaks if T-001 changes?", "what does R-2 rest on?":
the record is read in the project's graph (kernel/graph_node.py ``detail``): what rests on it (downstream) or what it
rests on (upstream), the first eight with their kinds and how many more, and Take me there to the map focused on it
two hops out. When what rests on it holds untested items, the graph's fixes are proposed (kernel/graph_chat.py). An
unknown record says so, with the nearest names. Showing or hiding the map's layers is kernel/graph_layers_chat.py's.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

DEPENDS = re.compile(r"\bwhat (?:depends|rests|relies|builds) on\b|\bwhat breaks if\b|\bimpact of (?:changing )?"
                     r"(?=\S*\d)|\bwhat does .{1,60} (?:rest|depend|rely) on\b", re.I)
UP = re.compile(r"\bwhat does .{1,60} (?:rest|depend|rely) on\b", re.I)
RULE = re.compile(r"\brule:[\w.:-]+")
SHOWN = 8
GRAPH = re.compile(r"\b(?:graph|map)\b", re.I)


def asks(question: str) -> bool:
    """A dependency question about a record the words name (or on the map): "what depends on this change?" without
    an id stays with the answerers of changes and alignment."""
    q = str(question or "")
    return bool(DEPENDS.search(q)) and (node_in(q) is not None or bool(GRAPH.search(q)))


def node_in(question: str) -> str | None:
    from kernel.graph_assist import NODE_ID

    m = RULE.search(question) or NODE_ID.search(question)
    return m.group(0).rstrip(".?") if m else None


def _nearest(project: Any, node: str) -> list[str]:
    from kernel.graph_view import project_found

    found = project_found(project) or {"nodes": {}}
    names = sorted({str(n).split("@")[0] for n in found["nodes"]})
    near = difflib.get_close_matches(node, names, n=4, cutoff=0.5)
    return near or [n for n in names if n.split("-")[0] == node.split("-")[0]][:4]


def _impact(project: Any, node: dict[str, Any]) -> str:
    """For one of Rihmasto's own requirements: the tasks a change would reopen and the releases that carry it."""
    rid = str(node.get("id") or "").split("@")[0]
    if node.get("context") or not re.fullmatch(r"R-\d+", rid):
        return ""
    from kernel.graph import build

    res = (build(project).view("person").impact([rid]).get("result") or {})
    tasks, releases = res.get("tasks_reopened") or [], res.get("releases_carrying") or []
    parts = ([f"a change would reopen {len(tasks)} task{'s' if len(tasks) != 1 else ''} ({', '.join(tasks[:4])})"]
             if tasks else []) + ([f"{len(releases)} release{'s' if len(releases) != 1 else ''} carry it "
                                   f"({', '.join(str(r.get('release')) for r in releases[:3])})"] if releases else [])
    return (" " + "; ".join(parts).capitalize() + ".") if parts else ""


def _detail(project: Any, node: str, gc: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    from kernel import graph_node

    try:
        return graph_node.detail(project, node), None
    except KeyError as exc:
        why = str(exc.args[0] if exc.args else exc)
        if "cannot be measured" in why:
            return None, gc._out(f"Not measured: {why}.", gc._route(project, ""), "graph_focus")
        near = _nearest(project, node)
        extra = f" The nearest names: {', '.join(near)}." if near else ""
        return None, gc._out(f"There is no {node} in {gc._where(project)}'s graph.{extra}",
                             gc._route(project, ""), "graph_focus")


def _untested(project: Any, rows: list[dict[str, Any]]) -> bool:
    """Whether any downstream requirement, criterion or project rule in ``rows`` is actually untested."""
    from kernel.graph_view import project_found

    nodes = (project_found(project) or {}).get("nodes") or {}
    for r in rows:
        n = nodes.get(r["id"]) or {}
        kind, issues = n.get("kind") or r.get("kind"), set(n.get("issues") or ())
        if (kind == "requirement" and "untested" in issues) or (kind == "criterion" and "criterion_untested" in issues):
            return True
        if kind == "native_rule" and not (n.get("detail") or {}).get("tests"):
            return True
    return False


def _fixes(factory: Any, project: Any, persona: str, up: bool, rows: list[dict[str, Any]],
           gc: Any) -> tuple[str, list[dict[str, Any]]]:
    if up or not _untested(project, rows):
        return "", []
    _, propose = gc._graph_fixes(factory, project, persona)
    if not propose:
        return "", []
    return " Some of them are not tested yet: Rihma proposes the graph's fixes below.", propose[:2]


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    if not asks(q):
        return None
    from kernel import graph_chat as gc

    if project is None:
        return gc._out("Open a project first: what depends on a record is read in its own Knowledge graph.", "#/graph",
                       "graph_focus")
    node = node_in(q)
    if node is None:
        return gc._out("Name the record: an id such as R-1, R-1-AC-1, T-001 or rule:<its ref>.", gc._route(project, ""),
                       "graph_focus")
    d, err = _detail(project, node, gc)
    if err is not None or d is None:
        return err
    up = bool(UP.search(q))
    rows, more = (d["upstream"], d["upstream_more"]) if up else (d["downstream"], d["downstream_more"])
    route = gc._route(project, f"focus={node}&hops=2")
    if not rows:
        text = f"Nothing {'is under' if up else 'rests on'} {node} in {gc._where(project)}'s graph yet."
        return gc._out(text, route, "graph_focus", sources=[node])
    said = ", ".join(f"{r['short']} ({r['kind']})" for r in rows[:SHOWN]) + (f", +{more} more" if more else "")
    total = len(rows) + more
    text = (f"{node} rests on {total}: {said}." if up else f"{total} rest on {node}: {said}.")
    text += "" if up else _impact(project, d["node"])
    extra, propose = _fixes(factory, project, persona, up, rows, gc)
    return gc._out(text + extra + " Take me there to see them on the map.", route, "graph_focus", propose, [node])


__all__ = ["DEPENDS", "answer", "asks", "node_in"]
