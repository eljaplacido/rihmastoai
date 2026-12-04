"""What needs you on the Live map (FR-LMP1, FB-0003): the kernel's list of the same rule the map's view draws.

cockpit/static/mycelium.js lists "N things need you" as the nodes whose state is attention or missing (``needsYou``),
and its Needs attention group never lets a lens hide them. This is that rule over kernel/mycelium.py ``graph``, so
Ask Rihma says the same list in words:

- ``needs_you(project)``: each node that needs you, attention first, then the blind spots not connected yet, with
  its layer in words, what it says, why, the place to fix it (its route) and its question for Ask Rihma;
- ``across(factory)``: per project, how many and the first, the most first; archived projects are left out.

Reading only.
"""

from __future__ import annotations

from typing import Any

NEEDS = ("attention", "missing")
LAYER_WORD = {"soil": "your IDE and tools", "core": "Rihmasto", "canopy": "where it runs"}


def needs(node: dict[str, Any]) -> bool:
    """The view's rule (mycelium.js ``needsYou``): attention or missing."""
    return node.get("state") in NEEDS


def item(node: dict[str, Any]) -> dict[str, Any]:
    return {"id": node["id"], "label": node["label"], "state": node["state"], "layer": node["layer"],
            "layer_word": LAYER_WORD.get(node["layer"], node["layer"]), "sub": node.get("sub"),
            "why_missing": node.get("why_missing"), "route": node.get("route"),
            "ask_question": node.get("ask_question"), "next_op": (node.get("metrics") or {}).get("next_op")}


def of_graph(graph: dict[str, Any]) -> list[dict[str, Any]]:
    """The items of one map, attention before missing, each in the map's own order."""
    nodes = [n for n in graph.get("nodes") or [] if needs(n)]
    return [item(n) for n in sorted(nodes, key=lambda n: NEEDS.index(n["state"]))]


def needs_you(project: Any) -> list[dict[str, Any]]:
    from kernel import mycelium

    return of_graph(mycelium.graph(project))


def across(factory: Any) -> list[dict[str, Any]]:
    """Per listed project: how many things need you on its map and the first; the most first, none left out but the
    archived ones (and Rihmasto's own records, whose ids start with an underscore)."""
    from kernel.project_archive import is_archived

    out = []
    for p in factory.projects():
        if p.pid.startswith("_") or is_archived(p):
            continue
        got = needs_you(p)
        out.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "count": len(got),
                    "attention": sum(1 for i in got if i["state"] == "attention"),
                    "first": got[0] if got else None})
    return sorted(out, key=lambda r: (-r["attention"], -r["count"], r["title"]))


__all__ = ["LAYER_WORD", "NEEDS", "across", "item", "needs", "needs_you", "of_graph"]
