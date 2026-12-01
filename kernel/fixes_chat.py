"""Ask Rihma, by rule, for "what should I fix first?" (F2, FR-FIX1), across every project or within one.

The answer is the suggestion hub's ranked fixes (kernel/fixes_hub.py): each with its impact ("P1, a real failure,
on 3 projects") and its evidence in numbers, the first ones proposed as ``apply_fixes`` for the person to confirm:
one confirmation applies a fix to every project it fits, a critical one is proposed for one project only. Within a
project that has an assessment, its findings to fix first follow (kernel/assess_priority.py), as before; with no
fix to suggest there, the assessment's answer is the whole answer. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "apply_fixes": ("Apply Rihma's suggested fixes", "POST", "/api/fixes/apply", ("fixes",),
                    ("fixes", "projects", "skip"), "fixes_apply"),
}
ASKS = re.compile(
    r"\b(fix first|first to fix|what (should|do|can|must) (i|we) fix|which fixes|what needs fixing|"
    r"where (do|should) (i|we) start fixing|what does rihma suggest|rihma suggests|suggested fixes|"
    r"mitä korjaan|korjaa\w* ensin)\b", re.I)
SHOWN = 5        # fixes named in the answer
PROPOSED = 3     # of them, proposed to apply


def asks(question: str, in_project: bool = False) -> bool:
    """Whether the question asks what to fix first (in a project, also any assessment priority question)."""
    from kernel import assess_priority

    q = str(question or "")
    return bool(ASKS.search(q)) or (in_project and assess_priority.asks_priorities(q))


def _proposal(factory: Any, row: dict[str, Any], persona: str, project: Any) -> dict[str, Any] | None:
    from kernel import assistant_ops

    pids = row["projects"][:1] if row["critical"] else row["projects"]
    n = len(pids)
    summary = f"{row['title']}: {n} project{'s' if n != 1 else ''}" + (" (critical: on its own)" if row["critical"]
                                                                        else "")
    return assistant_ops.proposal(factory, "apply_fixes", {"fixes": [row["id"]], "projects": pids},
                                  persona=persona, project=project, summary=summary)


def _line(row: dict[str, Any]) -> str:
    ev = row.get("evidence") or {}
    said = f": {ev['said']}" if ev.get("said") else ""
    return f"{row['rank']}. {row['title']} ({row['impact']}){said}"


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """The ranked fixes with the first ones proposed; None when the question is not this rule's."""
    from kernel import assess_priority, fixes_hub
    from kernel.learn import FACTORY_PID

    here = project if project is not None and project.pid != FACTORY_PID else None
    if not asks(question, here is not None):
        return None
    assessed = assess_priority.answer(here) if here is not None and assess_priority.asks_priorities(question) \
        else None
    rows = fixes_hub.suggest(factory, here)
    if rows:
        return _ranked(factory, here, rows, persona, assessed)
    return assessed if here is not None else _shape(NOTHING, "#/projects", [], [])


NOTHING = ("Nothing to fix that Rihma knows of across your projects right now. Each area (Health, Automations, "
           "signals, agents, Insights) suggests its fixes here as it finds them.")


def _ranked(factory: Any, here: Any, rows: list[dict[str, Any]], persona: str,
            assessed: dict[str, Any] | None) -> dict[str, Any]:
    """The ranked fixes in words, the first ones proposed; an assessment's own answer after them."""
    where = f"in {here.meta.get('title') or here.pid}" if here is not None else "across your projects"
    head = f"Rihma suggests, {where}, most important first ({len(rows)} in all):"
    text = "\n".join([head, *(_line(r) for r in rows[:SHOWN])])
    propose = [p for p in (_proposal(factory, r, persona, here) for r in rows[:PROPOSED]) if p]
    route = f"#/p/{here.pid}/overview" if here is not None else "#/projects"
    if assessed:
        return assessed | {"answer": text + "\n\n" + assessed["answer"], "fixes": rows[:SHOWN],
                           "propose": [*propose, *(assessed.get("propose") or [])]}
    return _shape(text + "\nConfirm one below: it is applied to every project it fits, signed once.", route,
                  propose, rows[:SHOWN])


def _shape(text: str, route: str, propose: list[Any], rows: list[Any]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "fixes_apply"}, "propose": propose,
            "dropped": [], "sources": [], "by": "rule", "matches": ["fixes_apply"], "fixes": rows}


__all__ = ["ASKS", "OPS", "answer", "asks"]
