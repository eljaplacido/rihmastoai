"""Ask Rihma shows or hides a layer of the Knowledge graph (FR-GRV3, M-222), by rule and without a model.

The graph draws layers (kernel/graph_context.py ``LAYERS``): Rihmasto's own records (governed), the project's own
rules and findings (native), its areas and documents (areas), its latest assessment (assessment), the groups people
named (groups) and the dashed placeholders of what is missing (gaps). The filter panel ticks them; Ask Rihma does
the same from words:

- "show only the game's own rules in the graph" -> only the native layer;
- "hide the assessment on the map" -> every layer but the assessment;
- "show the areas and documents in the knowledge graph" -> every layer, the areas named.

The answer says what each named layer holds now, counted from the view with that layer alone, and Take me there
opens the map with those layers ticked. Showing or hiding a layer changes nothing: it is a read.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.graph_context import LAYERS

LAYER_WORDS: dict[str, re.Pattern[str]] = {
    "governed": re.compile(r"\brihmasto'?s (?:own )?records\b|\bgoverned\b|\b(?:only|hide|just) (?:the )?records\b"
                           r"|\brecords layer\b", re.I),
    "native": re.compile(r"\bown (?:rules|findings)\b|\bits rules\b|\bproject'?s rules\b|\bnative\b|\bfindings\b",
                         re.I),
    "areas": re.compile(r"\bareas?\b|\bdocuments?\b|\bdocs\b|\bfolders?\b", re.I),
    "assessment": re.compile(r"\bassessments?\b|\bchecks\b", re.I),
    "groups": re.compile(r"\bnamed groups?\b|\bgroups\b", re.I),
    "gaps": re.compile(r"\bmissing\b|\bgaps?\b|\bplaceholders?\b", re.I),
}
LAYER_SAID = {"governed": "Rihmasto's own records", "native": "the project's own rules and findings",
              "areas": "its areas and documents", "assessment": "its latest assessment's checks",
              "groups": "the groups people named", "gaps": "the placeholders of what is missing"}
HIDE = re.compile(r"\b(?:hide|turn off|switch off|without|leave out|exclude|drop|remove)\b", re.I)
ONLY = re.compile(r"\b(?:only|just)\b", re.I)
SHOW = re.compile(r"\b(?:show|turn on|switch on|include|bring back|add)\b", re.I)
GRAPH = re.compile(r"\b(?:graph|map)\b", re.I)
BY_MODE = re.compile(r"\b(?:by|per)\s+(?:who decided|decider|areas?|parts?|folder|communit(?:y|ies)|links?|time|date"
                     r"|day|kinds?|type|family|projects?|persona|groups?)\b", re.I)
# a bubble, a pin, a saved view, a node explained, and the live map are other answers
OTHERS = re.compile(r"\bclusters?\b|\bhome\b|\bsave\b|\bexplain\b|\blive map\b|\bmycelium\b", re.I)
MISSING_Q = re.compile(r"\bwhat(?:'s| is) missing\b|\bfill (?:the |its )?(?:knowledge )?gaps\b", re.I)


def named(question: str) -> list[str]:
    """The layers the words name, in the graph's own order."""
    return [layer for layer in LAYERS if LAYER_WORDS[layer].search(question)]


def asks(question: str) -> bool:
    """A question that shows, hides or keeps only a layer of the graph: a verb, the graph or map, a layer word; not
    a grouping ("by area"), not the least covered, and not "show what is missing" (that is the map's gaps answer)."""
    q = str(question or "")
    verb = HIDE.search(q) or ONLY.search(q) or SHOW.search(q) or re.search(r"\blayers?\b", q, re.I)
    if not (verb and GRAPH.search(q) and named(q)) or BY_MODE.search(q) or OTHERS.search(q) or _theirs(q):
        return False
    return not (_missing(q) and not (HIDE.search(q) or ONLY.search(q)))


def _theirs(q: str) -> bool:
    """The map's other answers keep their questions: the least covered, a grouping, naming a cluster, why together."""
    from kernel.graph_chat import CLUSTER, FORMALIZE, WEAKEST, WHY

    return any(rx.search(q) for rx in (WEAKEST, CLUSTER, FORMALIZE, WHY))


def _missing(q: str) -> bool:
    """What is missing, or the gaps in the graph: the map's gaps answer, unless the words hide a layer or keep only."""
    from kernel.graph_chat import MISSING

    return bool(MISSING_Q.search(q) or MISSING.search(q))


def chosen(question: str) -> tuple[list[str], list[str]]:
    """(the layers drawn, the layers the words name): only the named, every layer but the hidden, or every layer."""
    said = named(question)
    if HIDE.search(question):
        return [x for x in LAYERS if x not in said], said
    if ONLY.search(question):
        return said, said
    return list(LAYERS), said


def _count(factory: Any, project: Any, layer: str) -> int | None:
    """How many records the layer holds now; None when the graph cannot be measured (never 0 then)."""
    from kernel.graph_view import factory_view, parse_filters, project_view

    f = parse_filters({"layers": layer, "limit": "1", "audience": "assistant"})
    view = project_view(project, f) if project is not None else factory_view(factory, f)
    return int(view["counts"]["matching"]) if view.get("outcome") == "answered" else None


def _held(n: int | None) -> str:
    if n is None:
        return "not measured now"
    return f"{n} record{'s' if n != 1 else ''}"


def answer(factory: Any, project: Any, question: str) -> dict[str, Any]:
    """The map with the layers the words ask for, what each named layer holds, and Take me there."""
    drawn, said = chosen(question)
    query = "layers=" + ",".join(drawn)
    route = (f"#/p/{project.pid}/graph" if project is not None else "#/graph") + "?" + query
    where = str(project.meta.get("title") or project.pid) if project is not None else "every project"
    held = "; ".join(f"{LAYER_SAID[x]}: {_held(_count(factory, project, x))}" for x in said)
    hidden = [LAYER_SAID[x] for x in LAYERS if x not in drawn]
    text = (f"The Knowledge graph of {where} with {', '.join(LAYER_SAID[x] for x in drawn)}"
            + (f", leaving out {', '.join(hidden)}" if hidden else "") + f". Now: {held}. "
            "Take me there opens it with those layers ticked; the Layers in the filter panel change them, and "
            "Saved views keeps them for you. Showing or hiding a layer changes no record.")
    control = "graph_layers"
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": [], "dropped": [],
            "sources": [project.pid] if project is not None else [], "by": "graph",
            "matches": ["graph" if project is not None else "graph_all"]}


__all__ = ["LAYER_WORDS", "answer", "asks", "chosen", "named"]
