"""One node of the knowledge graph in depth (FR-GRV2): every link it has, what it rests on, what rests on it, and
its trail in the ledger.

The details panel used to list only the links inside the slice drawn. ``detail(project, node)`` reads the whole
graph instead (kernel/graph_view.py ``project_found``, the graph's own nodes and the project's context):

- **links**: every edge in and out, grouped by relation, each with the other end's short id and kind;
- **upstream** and **downstream**: for one of Rihmasto's own records, the graph's own walk (kernel/graph.py
  ``walk``, a model's proposal never walked through); for a context node (an area, a rule, a check), the links of
  the context; at most MAX_CHAIN each way, with how many more;
- **trail**: the ledger record the node began at, and those that name it (its id, its requirement id or its card), each
  with its sequence number, kind, time and who signed it as which persona, at most MAX_TRAIL;
- **source**: the file and line the record is kept in;
- **clusters** (FR-GRV3): the cluster it is in for each way the map groups (kernel/graph_node_clusters.py), an
  empty list when not measured, never a cluster of 0.

A node with no links says so, and its fix where there is one (a placeholder's own). Read for a person: the audience
filter and ``clean`` apply as for the view; the holdout custody is never read.
"""

from __future__ import annotations

import json
from collections import deque
from typing import Any

from kernel.graph import build

MAX_CHAIN, MAX_TRAIL, MAX_LINKS, SCAN = 30, 20, 120, 4000


def _short(nodes: dict[str, Any], nid: str) -> dict[str, Any]:
    n = nodes.get(nid) or {}
    return {"id": nid, "short": n.get("short") or nid, "kind": n.get("kind") or "",
            "family": n.get("family") or "other"}


def _bfs(start: str, edges: list[dict[str, Any]], forward: bool) -> list[str]:
    nxt: dict[str, list[str]] = {}
    for e in edges:
        a, b = (e["from"], e["to"]) if forward else (e["to"], e["from"])
        nxt.setdefault(a, []).append(b)
    seen, queue, out = {start}, deque([(start, 0)]), []
    while queue:
        at, d = queue.popleft()
        if d >= 3:
            continue
        for other in nxt.get(at, []):
            if other not in seen:
                seen.add(other)
                out.append(other)
                queue.append((other, d + 1))
    return out


def _chains(project: Any, n: dict[str, Any], found: dict[str, Any]) -> tuple[list[str], list[str]]:
    """What the node rests on and what rests on it: the graph's own walk for its records, else the context's."""
    if not n.get("context"):
        graph = build(project).view("person")
        if n["node"] in graph.nodes:
            up, _, _ = graph.walk([n["node"]], upstream=True)
            down, _, _ = graph.walk([n["node"]], upstream=False)
            return up, down
    edges = [e for e in found["edges"] if not e.get("proposed")]
    return _bfs(n["id"], edges, True), _bfs(n["id"], edges, False)


def _names(n: dict[str, Any]) -> list[str]:
    """The ids a ledger record would name the node by."""
    d = n.get("detail") or {}
    out = [str(n["node"])]
    for key in ("rid", "plain", "card", "task", "criterion"):
        if d.get(key):
            out.append(str(d[key]))
    if n["kind"] == "group" and n["node"].startswith("group:"):
        out.append(n["node"].split(":", 1)[1])
    return [x for x in dict.fromkeys(out) if len(x) >= 3]


def trail(project: Any, n: dict[str, Any]) -> list[dict[str, Any]]:
    """The ledger records that name the node, oldest first, at most MAX_TRAIL (the newest kept)."""
    names = _names(n)
    found = []
    for rec in project.ledger().records()[-SCAN:]:
        event = rec.get("event") if isinstance(rec, dict) else None
        if not isinstance(event, dict):
            continue
        text = json.dumps(event.get("payload") or {}, ensure_ascii=False)
        if rec.get("seq") == n.get("seq") or any(f'"{name}"' in text for name in names):   # its own start, or named
            payload = event.get("payload") or {}
            found.append({"seq": rec.get("seq"), "kind": event.get("kind"), "at": event.get("at"),
                          "person": payload.get("person") or payload.get("by"), "persona": payload.get("persona")})
    return found[-MAX_TRAIL:]


def _links(nodes: dict[str, Any], edges: list[dict[str, Any]], nid: str) -> list[dict[str, Any]]:
    out = []
    for e in edges:
        if nid not in (e["from"], e["to"]):
            continue
        mine = e["from"] == nid
        out.append({"rel": e["rel"], "dir": "out" if mine else "in", "origin": e["origin"],
                    "proposed": e.get("proposed", False), "other": _short(nodes, e["to"] if mine else e["from"])})
    return out


def _resolved(found: dict[str, Any] | None, node: str) -> tuple[dict[str, Any], str]:
    if found is None:
        raise KeyError("the graph cannot be measured now")
    nid = node if node in found["nodes"] else found["aliases"].get(node)
    if nid is None or nid not in found["nodes"]:
        raise KeyError(f"no node {node} in this project's graph")
    return found, nid


def detail(project: Any, node: str) -> dict[str, Any]:
    """The node in depth, or KeyError when the project's graph has no such node (an alias is read as its node)."""
    from kernel.graph_node_clusters import memberships
    from kernel.graph_view import project_found

    found = project_found(project)
    found, nid = _resolved(found, node)
    nodes = found["nodes"]
    n = {k: v for k, v in nodes[nid].items() if not k.startswith("_")}
    links = _links(nodes, found["edges"], nid)
    up, down = _chains(project, n, found)
    d = n.get("detail") or {}
    return {"project": project.pid, "node": n, "links": links[:MAX_LINKS], "links_total": len(links),
            "upstream": [_short(nodes, i) for i in up[:MAX_CHAIN]], "upstream_more": max(0, len(up) - MAX_CHAIN),
            "downstream": [_short(nodes, i) for i in down[:MAX_CHAIN]],
            "downstream_more": max(0, len(down) - MAX_CHAIN), "trail": trail(project, n),
            "source": {"path": d.get("path") or n.get("record") or "", "line": d.get("line")},
            "clusters": memberships(found, nid),
            "empty": None if links else "Nothing links to this yet."}


__all__ = ["detail", "trail"]
