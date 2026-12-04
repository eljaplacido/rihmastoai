"""Ask Rihma pins a grouping's coverage strip to Home (FR-GRV3, M-224), by rule and without a model.

The Knowledge graph's widget on Home draws the coverage strip of the slice pinned (cockpit/static/graph_widget.js):
the clusters of its grouping, biggest gap first, each row with its Fix. "Put the area coverage of Trail game on my
Home" ("pin the graph's coverage by community to Home") proposes the same as Pin to Home on the map: a layout edit
that adds the Knowledge graph widget carrying that project and ``cluster=<mode>`` as its own slice (a graph widget
already on Home keeps its own), checked as every layout
edit is (kernel/assistant_rules.py ``check_layout_ops``) and previewed before it is kept. The answer names the rows
the strip shows now, read from the graph, and Take me there opens the map in that grouping beside Pin to Home.
"""

from __future__ import annotations

import re
from typing import Any

PIN = re.compile(r"\b(?:pin|put|add|place|show)\b[^?!]{0,120}?\b(?:on|to|onto)\s+(?:my |the )?(?:home|dashboard)\b",
                 re.I)
WHAT = re.compile(r"\bcoverage\b|\bknowledge graph\b|\bclusters?\b|\bgraph(?:'s| slice)\b|\bslice of the graph\b", re.I)
ROWS = 5


def asks(question: str) -> bool:
    q = str(question or "")
    return bool(PIN.search(q) and WHAT.search(q))


def mode_of(question: str) -> str:
    """The grouping the words name: "by area", or "the area coverage"; else the one the map resolves to."""
    from kernel.graph_chat import MODE_WORDS, _mode, _mode_in

    stated = _mode_in(question)
    if stated != "auto":
        return stated
    m = re.search(r"\b(" + MODE_WORDS + r")\s+coverage\b", question, re.I)
    return _mode(m.group(1)) if m else "auto"


def ranked(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The strip's order: the biggest gap first, then the largest, then by name (graph_compare.js does the same)."""
    return sorted(clusters, key=lambda c: (-c["gap_score"], -c["size"], c["label"]))


def ops_for(pid: str, mode: str, name: str) -> list[dict[str, Any]]:
    """One op: the new widget carries its own slice, so no op names a graph widget already on Home."""
    return [{"op": "add", "widget": "graph", "size": "M", "view": "chart",
             "filter": {"project": pid, "query": f"cluster={mode}", "name": name[:60]}}]


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel.assistant_rules import check_layout_ops
    from kernel.graph_chat import _cover, _out, _route, _view, _where

    view = _view(factory, project, mode_of(question))
    if view.get("outcome") != "answered":
        return _out("The graph cannot be measured now: " + "; ".join(view.get("causes") or []) + ".",
                    _route(project, ""), "graph_pin")
    mode, rows = view["mode"], ranked(view.get("clusters") or [])
    name = f"{_where(project)} by {mode}"
    ops = ops_for(project.pid if project is not None else "", mode, name)
    why = f"the coverage strip of {name}, each row with its Fix"
    propose = [] if check_layout_ops(ops, ["graph"]) else [
        {"action": "layout_edit", "args": {"ops": ops, "reason": why}, "persona": persona,
         "project": project.pid if project is not None else None}]
    top = "; ".join(f"{c['label']} ({_cover(c)})" for c in rows[:ROWS]) or "one group only, nothing to compare yet"
    text = (f"Rihma proposes to pin the coverage strip of {_where(project)} grouped by {mode} to your Home: the top "
            f"{min(ROWS, len(rows))} rows now, biggest gap first: {top}. On Home each row opens its cluster and has "
            "its Fix. Confirm below (you see a preview first), or Take me there and press Pin to Home.")
    return _out(text, _route(project, f"cluster={mode}"), "graph_pin", propose, [c["id"] for c in rows[:ROWS]])


__all__ = ["answer", "asks", "mode_of", "ops_for", "ranked"]
