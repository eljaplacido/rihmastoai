"""The Knowledge graph over MCP (FR-N3-AC-4, M-230), registered on Rihma's MCP server (mcp/server.py) with one line.

Three reads, each as the cockpit's map serves it, for the audience ``assistant`` (kernel/graph_view.py):

- ``rihma_graph`` ``{pid, cluster?, layers?, q?, focus?}``: the project's map, trimmed: counts, clusters (label,
  size, tested of testable, gap score, why they are together), issues, and the first 200 nodes and edges;
- ``rihma_graph_node`` ``{pid, id}``: one record in depth (kernel/graph_node.py ``detail``): its links, what it rests
  on and what rests on it, its trail, source and clusters;
- ``rihma_graph_depends`` ``{pid, id, direction?}``: what rests on it (``down``, the default) or what it rests on
  (``up``), and for one of Rihmasto's own requirements the tasks a change would reopen and the releases that carry
  it (kernel/graph.py ``impact``).

A graph that cannot be measured answers ``not_measured`` with its causes, never an empty map read as nothing. Nothing
is written. The server redacts holdout content from every answer, as for every other tool.
"""

from __future__ import annotations

from typing import Any

from kernel import graph_cluster, graph_context
from mcp.paginate import paginate_graph

SHOWN = 200


def _trimmed(view: dict[str, Any]) -> dict[str, Any]:
    if view.get("outcome") != "answered":
        return {"project": view.get("project"), "outcome": "not_measured", "causes": view.get("causes") or []}
    clusters = [{"id": c["id"], "label": c["label"], "size": c.get("size", c.get("items")),
                 "tested": c.get("tested"), "testable": c.get("testable"), "gap_score": c.get("gap_score"),
                 "why": c.get("why")} for c in view.get("clusters") or []]
    nodes = view.get("nodes") or []
    edges = view.get("edges") or []
    return {"project": view.get("project"), "outcome": "answered", "mode": view.get("mode"),
            "counts": view.get("counts"), "clusters": clusters, "issues": view.get("issues"),
            "nodes": [{k: n.get(k) for k in ("id", "kind", "short", "state", "layer", "cluster") if k in n}
                      for n in nodes[:SHOWN]],
            "edges": [{k: e.get(k) for k in ("from", "to", "rel", "proposed") if k in e} for e in edges[:SHOWN]],
            "more": {"nodes": max(0, len(nodes) - SHOWN), "edges": max(0, len(edges) - SHOWN)},
            "layers": list(graph_context.LAYERS)}


def graph(project: Any, *, cluster: str | None = None, layers: str | None = None, q: str | None = None,
          focus: str | None = None, limit: str | None = None, offset: str | None = None) -> dict[str, Any]:
    from kernel.graph_view import parse_filters, project_view

    f = parse_filters({"cluster": cluster or "auto", "layers": layers or "", "q": q or "", "focus": focus or "",
                       "hops": "2" if focus else "1", "audience": "assistant", "limit": str(SHOWN)})
    return paginate_graph(_trimmed(project_view(project, f)), limit=limit, offset=offset)


def node(project: Any, nid: str) -> dict[str, Any]:
    from kernel import graph_node

    try:
        return {"outcome": "answered", **graph_node.detail(project, nid)}
    except KeyError as exc:
        why = str(exc.args[0] if exc.args else exc)
        if "cannot be measured" in why:
            return {"project": project.pid, "outcome": "not_measured", "causes": [why]}
        raise KeyError(f"{why}; rihma_graph lists its records") from None


def depends(project: Any, nid: str, direction: str = "down") -> dict[str, Any]:
    d = node(project, nid)
    if d["outcome"] != "answered":
        return d
    up = direction == "up"
    out = {"project": project.pid, "outcome": "answered", "node": {k: d["node"].get(k) for k in ("id", "kind",
                                                                                                    "short")},
           "direction": "up" if up else "down",
           "records": d["upstream"] if up else d["downstream"],
           "more": d["upstream_more"] if up else d["downstream_more"]}
    rid = str(d["node"].get("id") or "").split("@")[0]
    if not up and not d["node"].get("context") and rid.startswith("R-"):
        from kernel.graph import build

        res = build(project).view("assistant").impact([rid]).get("result") or {}
        out["impact"] = ({"not_measured": f"{rid} is in no contract yet: compile the spec to read its tasks and "
                                          "releases"} if not res or rid in (res.get("unknown_requirements") or ()) else
                         {k: res.get(k) for k in ("criteria", "tasks_reopened", "releases_carrying")})
    return out


def register(ns: dict[str, Any]) -> None:
    """Add the three tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    from mcp.area_tools import refusing

    p, pid_arg = ns["_p"], ns["PID_ARG"]
    node_arg = p("Record id: R-1, R-1-AC-1, T-001, C-0004 or rule:<ref>.", limit=200)
    ns["TOOLS"].update({
        "rihma_graph": {
            "title": "The Knowledge graph", "read": True,
            "params": {"pid": pid_arg,
                       "cluster": p("Grouping mode (default auto).", required=False, limit=12,
                                    enum=list(graph_cluster.MODES)),
                       "layers": p("Comma-separated layers: " + ", ".join(graph_context.LAYERS) + ".", required=False,
                                   limit=120),
                       "q": p("Filter by record name.", required=False, limit=200),
                       "focus": p("Record id to centre on (2 hops).", required=False, limit=200),
                       "limit": p("Page size.", required=False, limit=10),
                       "offset": p("Offset.", required=False, limit=10)},
            "description": "Project Knowledge graph: counts, clusters (tested ratio, why grouped), issues and first "
                           "200 nodes and edges. Read-only; not measured says why."},
        "rihma_graph_node": {
            "title": "A record on the Knowledge graph", "read": True, "params": {"pid": pid_arg, "id": node_arg},
            "description": "One Knowledge graph record in depth: links, upstream/downstream, ledger trail, source and "
                           "clusters."},
        "rihma_graph_depends": {
            "title": "What depends on a record", "read": True,
            "params": {"pid": pid_arg, "id": node_arg,
                       "direction": p("down (default: what rests on it) or up (what it rests on).", required=False,
                                      limit=4, enum=["down", "up"])},
            "description": "What rests on (or underpins) a Knowledge graph record, plus reopened tasks and releases "
                           "for a requirement."},
    })
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def tool_graph(self: Any, pid: str, cluster: str | None = None, layers: str | None = None, q: str | None = None,
                   focus: str | None = None, limit: str | None = None, offset: str | None = None) -> dict[str, Any]:
        return graph(self._project(pid), cluster=cluster, layers=layers, q=q, focus=focus, limit=limit, offset=offset)

    def tool_graph_node(self: Any, pid: str, id: str) -> dict[str, Any]:   # noqa: A002 - the tool's own name
        return node(self._project(pid), id)

    def tool_graph_depends(self: Any, pid: str, id: str, direction: str | None = None) -> dict[str, Any]:  # noqa: A002
        return depends(self._project(pid), id, direction or "down")

    cls.tool_graph = refusing(tool_graph, tool_error)
    cls.tool_graph_node = refusing(tool_graph_node, tool_error)
    cls.tool_graph_depends = refusing(tool_graph_depends, tool_error)


__all__ = ["depends", "graph", "node", "register"]
