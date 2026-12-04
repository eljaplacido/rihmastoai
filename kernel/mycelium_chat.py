"""Ask Rihma on the Live map of a project (FR-LMP1-AC-2): the same "things need you" list the map's view shows, in
words, each with its place to fix it, and the next step proposed by rule.

"what needs me on the live map?", "things need you", "what does the visual map show?", "blind spots on the map" (a
needs, attention or blind spot intent next to the map; the map's name alone stays its own explanation): by
rule from kernel/map_attention.py (the view's own rule over kernel/mycelium.py ``graph``), each node that needs you
with its layer in words, what it says, why, and its route; Take me there opens the map's list (control
``map_attention``), where each item has Open. Proposed by rule, a person confirming, signed:

- Read the repository (``align_scan``) when the spec has no contract and the repository was never read;
- Connect Claude Code (``ide_connect``) when no IDE or terminal agent trace is found.

A blind spot (missing) is said as not connected yet, never as a failure; "Nothing on the map needs you right now" only
when the list is empty.
"""

from __future__ import annotations

import re
from typing import Any

# a needs / attention / blind spot intent next to the map, never the map's name alone: "what is the live map?",
# "where is the agent map?" and "open the live map" stay the map's own explanation and place, and "which things need
# me today?" the Inbox's (M-097, M-254)
_MAP = r"(?:the |my |this )?(?:live |visual |mycelium |agent )?map"
_NEED = r"(?:needs?|wants?|attention|blind spots?)"
ASKS = re.compile(r"\bthings need you\b|\b" + _NEED + r"\b[^?.!]{0,30}\bon " + _MAP + r"\b|"
                  r"\b(?:live|visual|mycelium|agent) map\b[^?.!]{0,30}\b" + _NEED + r"\b|"
                  r"\bwhat does " + _MAP + r" (?:say|show)\b|\bblind spots? (?:on|in) " + _MAP + r"\b|"
                  r"\b(?:the )?map'?s blind spots?\b|\bmitä kartta\b", re.I)


def asks(question: str) -> bool:
    return ASKS.search(question or "") is not None


def _line(i: dict[str, Any]) -> str:
    kind = "needs attention" if i["state"] == "attention" else "not connected yet (a blind spot, not a failure)"
    why = f" {i['why_missing']}" if i.get("why_missing") else ""
    return f"- {i['label']} ({i['layer_word']}) {kind}: {i['sub']}.{why} Open: {i['route']}"


def _proposals(factory: Any, project: Any, persona: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    out = []
    for i in items:
        if i["id"] == "spec" and i.get("next_op") == "align_scan":
            p = assistant_ops.proposal(factory, "align_scan", {}, persona=persona, project=project,
                                       summary="Read the repository for alignment")
        elif i["id"] == "ide_agents":
            p = assistant_ops.proposal(factory, "ide_connect", {"project": project.pid, "tool": "claude"},
                                       persona=persona, project=project, summary="Connect Claude Code here")
        else:
            continue
        if p:
            out.append(p)
    return out


def said(project: Any, items: list[dict[str, Any]]) -> str:
    title = project.meta.get("title") or project.pid
    if not items:
        return f"Nothing on {title}'s Live map needs you right now: every signal is connected and calm."
    attn = sum(1 for i in items if i["state"] == "attention")
    head = (f"{len(items)} thing{'s' if len(items) != 1 else ''} need{'s' if len(items) == 1 else ''} you on "
            f"{title}'s Live map: {attn} need{'s' if attn == 1 else ''} attention, {len(items) - attn} "
            f"{'is a blind spot' if len(items) - attn == 1 else 'are blind spots'} not connected yet.")
    return "\n".join([head, *[_line(i) for i in items], "Next step: " + (items[0].get("why_missing") or
                                                                          f"open {items[0]['label']}.")])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The Live map's list in words for the open project; None when not asked or no project is open."""
    if project is None or project.pid.startswith("_") or not asks(question):
        return None
    from kernel import map_attention

    items = map_attention.needs_you(project)
    props = [] if project.meta.get("archived") else _proposals(factory, project, persona, items)
    return {"answer": said(project, items) + ("\nConfirm below, signed." if props else ""),
            "navigate": {"route": f"#/p/{project.pid}/map", "control": "map_attention"}, "propose": props,
            "dropped": [], "sources": ["the live map"], "by": "rule", "matches": ["map_attention", "map"],
            "map_attention": items}


__all__ = ["ASKS", "answer", "asks", "said"]
