"""Ask Rihma opens a cluster of the Knowledge graph's map in place, or collapses the map into bubbles (FR-GRV3, M-221),
by rule and without a model.

On a big map (cockpit/static/graph_bubbles.js: more than BUBBLE_AT nodes, or "Collapse all") each cluster is drawn
as one bubble: its size, how much of it is tested, its contradictions and what is missing as a ring of arcs. A
person expands one in place (E, a double click, or Expand in its panel). Ask Rihma does the same from words:

- "expand the apps/game/data cluster" ("open the docs cluster by area"): the cluster the words name, in the
  grouping they state (else the one the map resolves to, then every other), with its coverage, and Take me there to
  ``#/p/<pid>/graph?cluster=<mode>&expand=<cluster id>``;
- "collapse the map" ("show the clusters as bubbles"): ``collapse=all``; "expand all clusters": ``collapse=none``.

A name that is no cluster lists the clusters there are. The map's state lives in the route; nothing is written.
"""

from __future__ import annotations

import re
from typing import Any

EXPAND = re.compile(r"\b(?:expand|unfold)\b[^?!]{0,120}\bcluster\b"
                    r"|^\W*(?:please\s+|can you\s+)?open\b[^?!]{0,120}\bcluster\b", re.I)
EXPAND_ALL = re.compile(r"\b(?:expand|unfold|open) (?:all|every)(?: the)? clusters?\b|\bno bubbles\b", re.I)
COLLAPSE = re.compile(r"\bcollapse\b[^?!]{0,60}\b(?:map|graph|clusters?|bubbles?)\b|\bclusters? (?:as|into) "
                      r"bubbles\b|\bas bubbles\b", re.I)


GRAPH = re.compile(r"\b(?:graph|map|bubbles?)\b", re.I)
ELSEWHERE = re.compile(r"\blive map\b|\bmycelium\b|\bkubernetes\b|\bk8s\b", re.I)


def asks(question: str) -> bool:
    q = str(question or "")
    return bool(EXPAND_ALL.search(q) or COLLAPSE.search(q) or EXPAND.search(q)) and not ELSEWHERE.search(q)


def _route(project: Any, query: str) -> str:
    from kernel.graph_chat import _route as route

    return route(project, query)


def _out(text: str, route: str, sources: list[str] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "graph_expand"}, "propose": [], "dropped": [],
            "sources": sources or [], "by": "graph", "matches": ["graph"]}


def _whole(factory: Any, project: Any, collapse: str) -> dict[str, Any]:
    from kernel.graph_chat import _view, _where

    view = _view(factory, project, "auto")
    clusters = view.get("clusters") or [] if view.get("outcome") == "answered" else []
    if collapse == "all":
        said = "; ".join(f"{c['label']} ({c['size']})" for c in clusters[:5])
        text = (f"The map of {_where(project)} collapsed: each of its {len(clusters)} clusters is one bubble with its "
                f"size, how much is tested, its contradictions and what is missing" + (f": {said}" if said else "")
                + ". Take me there opens it; press E on a bubble, or Expand in its panel, to open it in place.")
    else:
        text = (f"The map of {_where(project)} with every cluster open, no bubbles: {len(clusters)} clusters. "
                "Take me there opens it; Collapse all in a cluster's panel folds them again.")
    mode = view.get("mode") or "auto"
    return _out(text, _route(project, f"cluster={mode}&collapse={collapse}"), [c["id"] for c in clusters[:5]])


def answer(factory: Any, project: Any, question: str) -> dict[str, Any] | None:
    """The map opened at the cluster the words name, or collapsed, or with every cluster open; None when the words
    name no cluster of the graph and do not say the graph (another kind of cluster is not this module's)."""
    from kernel.graph_chat import _cover, _view, _where, _why_found

    q = str(question or "")
    if EXPAND_ALL.search(q):
        return _whole(factory, project, "none")
    if COLLAPSE.search(q) and not EXPAND.search(q):
        return _whole(factory, project, "all")
    found = _why_found(factory, project, q)
    if found is None:
        if not GRAPH.search(q):
            return None
        view = _view(factory, project, "auto")
        names = ", ".join(c["label"] for c in (view.get("clusters") or [])[:8]) or "none yet"
        return _out(f"Name the cluster to expand; in {_where(project)} they are: {names}. On the map, collapse it and "
                    "press E on a bubble.", _route(project, "collapse=all"))
    view, c = found
    text = (f"{c['label']} (grouped by {view['mode']}): {_cover(c)}. Take me there opens the map in that grouping "
            "with this cluster expanded in place and its panel open (Formalize, Fix, Collapse); on a big map the "
            "other clusters stay bubbles.")
    return _out(text, _route(project, f"cluster={view['mode']}&expand={c['id']}"), [c["id"]])


__all__ = ["answer", "asks"]
