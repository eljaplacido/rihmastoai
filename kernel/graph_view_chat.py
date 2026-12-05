"""Ask Rihma saves a view of the Knowledge graph (FR-GRV3, M-229), by rule and without a model.

"Save this graph as 'Game rules by zone'" ("save the graph grouped by area with the project's own rules as 'Ford
laws'") proposes ``save_graph_view``: PUT /api/graph/prefs with the view added to the person's saved views for the
project (or the page across projects). The query is read from the words: the kinds, states and issues
(kernel/graph_assist.py ``filters_of``), the grouping ("by area", kernel/graph_chat.py) and the layers
(kernel/graph_layers_chat.py). The route adds it to the views the confirming person already has (``add_preset``), so
nothing saved is dropped; the same name replaces that view. A saved view is a preference, kept outside every ledger.

Ask Rihma cannot see what is drawn on the person's screen, so it saves what the words say; Save view on the map keeps
the exact filters, the opened cluster and the nodes dragged into place.
"""

from __future__ import annotations

import re
from typing import Any

SAVE = re.compile(r"\bsave\b[^?!]{0,80}?\b(?:graph|map)\b", re.I)
NAMED = re.compile(r"\bas\s+['\"‘“]([^'\"’”]{1,60})['\"’”]"
                   r"|\bas\s+(?:a view (?:called|named)\s+)?([^'\"?!.]{2,60})\s*[.?!]?\s*$", re.I)
MAX_NAME = 60


def asks(question: str) -> bool:
    q = str(question or "")
    return bool(SAVE.search(q)) and not re.search(r"\bsaved (?:graph )?views?\b.*\?$|\blive map\b", q, re.I)


def name_of(question: str) -> str | None:
    m = NAMED.search(question)
    if not m:
        return None
    name = (m.group(1) or m.group(2) or "").strip().strip(".")
    return name[:MAX_NAME] or None


def query_of(question: str) -> str:
    """The filter query the words ask for: kinds, states, issues, the grouping and the layers."""
    from dataclasses import replace

    from kernel.graph_assist import filters_of
    from kernel.graph_chat import _mode_in
    from kernel.graph_layers_chat import BY_MODE, HIDE, chosen, named

    f = filters_of(question)
    mode = _mode_in(question)
    rest = BY_MODE.sub(" ", question)
    if named(rest):
        drawn, _ = chosen(rest)
        layers = drawn if HIDE.search(rest) else named(rest)
        f = replace(f, layers=tuple(layers))
    if mode != "auto":
        f = replace(f, cluster=mode)
    return f.query()


def _slice(factory: Any, project: Any, query: str) -> str:
    from urllib.parse import parse_qsl

    from kernel.graph_view import factory_view, parse_filters, project_view

    f = parse_filters(dict(parse_qsl(query)))
    view = project_view(project, f) if project is not None else factory_view(factory, f)
    if view.get("outcome") != "answered":
        return "not measured now: " + "; ".join(view.get("causes") or [])
    n = view["counts"]["matching"]
    return f"{n} node{'s' if n != 1 else ''} match it now in {len(view.get('clusters') or [])} clusters"


def save_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """The proposal that saves the view, or how to name it."""
    from kernel import assistant_ops
    from kernel.graph_chat import _out, _route, _where

    name = name_of(question)
    words = question.replace(name, " ") if name else question
    query = query_of(words)
    route = _route(project, query)
    if not name:
        return _out("Name the view to save, in quotes: \"save this graph grouped by area as 'Game rules by zone'\". "
                    "Or Take me there and use Saved views, Save this view.", route, "graph_presets")
    scope = project.pid if project is not None else "*"
    preset = {"name": name, "query": query}
    prop = assistant_ops.proposal(factory, "save_graph_view", {"scope": scope, "add_preset": preset},
                                  persona=persona, project=project, summary=f"Save the graph view '{name}'")
    text = (f"Rihma proposes to save '{name}' as a view of the Knowledge graph of {_where(project)}: "
            f"{query or 'every record, the grouping chosen for you'}; {_slice(factory, project, query)}. "
            "It is added to your saved views (the same name replaces that view), for you only and in no ledger. "
            "Rihma saves what the words say; Save view on the map also keeps the opened cluster and the nodes you "
            "dragged into place.")
    return _out(text, route, "graph_presets", [prop] if prop else [], [scope])


__all__ = ["asks", "name_of", "query_of", "save_answer"]
