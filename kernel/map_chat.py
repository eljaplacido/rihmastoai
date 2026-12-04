"""Ask Rihma "what needs attention on the map?" in a project or across them (FR-LMP1-AC-4, FB-0003).

In a project it is the Live map's own answer (kernel/mycelium_chat.py): each thing that needs you in words, with its
place to fix it, Take me there opening the map's list (control ``map_attention``). With no project open, per project
how many things need you on its map and the first, the most first, Take me there opening the worst project's map.
Archived projects are left out. Reading only; nothing is proposed across projects.
"""

from __future__ import annotations

from typing import Any

from kernel import mycelium_chat


def across_answer(factory: Any) -> dict[str, Any]:
    from kernel import map_attention

    rows = map_attention.across(factory)
    open_ = [r for r in rows if r["count"]]
    if not open_:
        return {"answer": "Nothing on any project's Live map needs you right now.", "navigate": {"route": "#/projects",
                "control": None}, "propose": [], "dropped": [], "sources": ["the live map"], "by": "rule",
                "matches": ["map_attention"]}
    lines = ["What needs you on each project's Live map, the most first:"]
    for r in open_[:8]:
        f = r["first"]
        lines.append(f"- {r['title']}: {r['count']} (first: {f['label']}, {f['layer_word']}: {f['sub']})")
    worst = open_[0]
    lines.append(f"Take me there opens {worst['title']}'s map, where each has Open.")
    return {"answer": "\n".join(lines), "navigate": {"route": f"#/p/{worst['project']}/map",
                                                     "control": "map_attention"},
            "propose": [], "dropped": [], "sources": ["the live map"], "by": "rule", "matches": ["map_attention"],
            "map_attention_across": open_}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The map's "needs you" answer for the open project, or across projects with none open; else None."""
    if not mycelium_chat.asks(question):
        return None
    if project is not None and not project.pid.startswith("_"):
        return mycelium_chat.answer(factory, question, project, persona)
    return across_answer(factory)


__all__ = ["across_answer", "answer"]
