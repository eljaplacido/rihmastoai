"""Ask Rihma explains one node of the Knowledge graph from its whole neighbourhood (FR-GRV3, M-226), by rule.

"Explain R-1 in the knowledge graph", "tell me about rule ford.cross in the graph", "what is the apps/game/data area
in the map": the node is found by its governed id (R-1, T-001, ...), by a project rule's ref ("rule:" or a bare ref
the graph knows), a finding's id or an area's path. The answer is read from kernel/graph_node.py ``detail``:

- what it is, its state and its links one step away (as the map's details show them);
- how many records it rests on and rest on it, the first five of each;
- the cluster it is in for each way the map groups (kernel/graph_node_clusters.py);
- its last three entries in the ledger (who, as which persona, when) and the file and line it is kept in;
- the next step from its real state: untested -> a change asking for its test
  (``file_change``) for the deciders; linked to nothing -> Focus here; a contradiction -> Take me there to it.

Take me there focuses the map on it. Nothing is written until a person confirms a proposal, signed.
"""

from __future__ import annotations

import re
from typing import Any

SHOWN = 5
ASKS_ABOUT = re.compile(r"\b(?:explain|tell me about|what is|what's|describe)\b", re.I)
GRAPH_WORDS = re.compile(r"\b(?:graph|ontology)\b|\b(?:knowledge|the) map\b", re.I)
PREFIXED = re.compile(r"\b(rule|finding|area|doc|check|file)[:\s]+([\w./@-]{2,200})", re.I)
TOKEN = re.compile(r"[\w./@:-]{3,200}")
SEVERE = {"overturned", "refuted_basis", "broken_link", "ambiguous"}


def _found(project: Any) -> dict[str, Any] | None:
    from kernel.graph_view import project_found

    return project_found(project)


def node_in(question: str, project: Any) -> str | None:
    """The node a question about the graph names that is not one of Rihmasto's own ids: a rule, a finding, an area,
    a document, a check or a file, by its prefix or by a bare ref the graph knows; None when none."""
    q = str(question or "")
    if project is None or not (ASKS_ABOUT.search(q) and GRAPH_WORDS.search(q)):
        return None
    found = _found(project)
    if not found:
        return None
    nodes, aliases = found["nodes"], found.get("aliases") or {}
    for kind, ref in PREFIXED.findall(q):
        nid = f"{kind.lower()}:{ref.rstrip('.')}"
        if nid in nodes:
            return nid
    for tok in sorted(TOKEN.findall(q), key=len, reverse=True):
        tok = tok.rstrip(".")
        for nid in (tok, f"rule:{tok}", f"finding:{tok}", f"area:{tok}", str(aliases.get(tok) or "")):
            if nid and nid in nodes:
                return nid
    return None


def _chain(items: list[dict[str, Any]], more: int) -> str:
    n = len(items) + more
    first = ", ".join(x["short"] for x in items[:SHOWN])
    return f"{n}" + (f" ({first}{', ...' if n > SHOWN else ''})" if first else "")


def _clusters(d: dict[str, Any]) -> str:
    said = "; ".join(f"{c['mode_label']}: {c['label']} ({c['size']})" for c in d.get("clusters") or [])
    return f" On the map it is in {said}." if said else " Its clusters are not measured now."


def _trail(d: dict[str, Any]) -> str:
    last = (d.get("trail") or [])[-3:]
    if not last:
        return ""
    said = "; ".join(f"#{t['seq']} {str(t.get('kind') or '').replace('_', ' ')}"
                     + (f" by {t['person']}" if t.get("person") else "")
                     + (f" as {str(t['persona']).replace('_', ' ')}" if t.get("persona") else "")
                     + (f" at {t['at']}" if t.get("at") else "") for t in last)
    return f" Its latest history: {said}."


def _untested(n: dict[str, Any]) -> bool:
    if "untested" in (n.get("issues") or []):
        return True
    return n.get("kind") == "native_rule" and not (n.get("detail") or {}).get("tests")


def _next(factory: Any, project: Any, d: dict[str, Any], persona: str,
          focus: str) -> tuple[str, list[dict[str, Any]], str]:
    """The next step from the node's state: (words, proposals, the route Take me there opens)."""
    from kernel import assistant_ops

    n = d["node"]
    if set(n.get("issues") or []) & SEVERE:
        return (" Next: it holds a contradiction; Take me there opens it on the map with its issue.",
                [], focus + "&issues=1")
    if _untested(n):
        text = f"Add a test that shows {n['short']} works: {str(n.get('label') or '')[:300]}"
        change = assistant_ops.proposal(factory, "file_change", {"text": text}, persona=persona, project=project,
                                        summary=f"Ask for a test of {n['short']}")
        return (" Next: nothing tests it yet; Rihma proposes to ask the deciders for its test below; confirm it and "
                "it is filed, signed.", [change] if change else [], focus)
    if not d.get("links_total"):
        return " Next: it links to nothing yet; Focus here shows what is near it.", [], focus
    return " Next: Take me there focuses the map on it.", [], focus


def _opening(project: Any, node: str) -> tuple[str, str | None]:
    """What it is, its state and its links one step away (the map's details), and the node id the view found."""
    from kernel.graph_assist import _issue_texts, _neighbours
    from kernel.graph_view import Filters, project_view

    model = project_view(project, Filters(focus=node, hops=1, audience="assistant", limit=60))
    if model["outcome"] != "answered":
        return f"The graph of {model['title']} cannot be measured now: {'; '.join(model['causes'])}.", None
    if model["focus"] is None:
        return f"{node} is not a node of {model['title']}'s knowledge graph.", None
    n = next(x for x in model["nodes"] if x["id"] == model["focus"])
    links = _neighbours(model, n["id"])
    state = f" ({n['state']})" if n["state"] else ""
    text = (f"{n['short']} is a {n['kind'].replace('_', ' ')}{state} in {model['title']}: {n['label'].rstrip('.')}. "
            + (f"Links: {'; '.join(links)}. " if links else "It links to nothing yet. ")
            + " ".join(f"Issue: {i}" for i in _issue_texts(model, n)))
    return text, n["id"]


def deep_answer(factory: Any, project: Any, node: str, persona: str = "developer") -> dict[str, Any]:
    """One node explained from its whole neighbourhood, its clusters and its trail, with a next step."""
    from kernel import graph_node

    opening, nid = _opening(project, node)
    route = f"#/p/{project.pid}/graph?focus={node}&hops=1"
    propose: list[dict[str, Any]] = []
    if nid is None:
        route = f"#/p/{project.pid}/graph" if "not a node" in opening else route
        text = opening
    else:
        try:
            d = graph_node.detail(project, nid)
        except KeyError:
            d = None
        if d is None:
            text = opening
        else:
            step, propose, route = _next(factory, project, d, persona, route)
            src = d["source"]
            text = (opening.rstrip() + f" It rests on {_chain(d['upstream'], d['upstream_more'])} and "
                    f"{_chain(d['downstream'], d['downstream_more'])} rest on it." + _clusters(d) + _trail(d)
                    + (f" It is kept in {src['path']}" + (f":{src['line']}" if src.get("line") else "") + "."
                       if src.get("path") else "") + step)
    return {"answer": text.replace("  ", " ").strip(), "navigate": {"route": route, "control": "graph_focus"},
            "propose": propose, "dropped": [], "sources": [project.pid, node], "by": "graph", "matches": ["graph"]}


__all__ = ["deep_answer", "node_in"]
