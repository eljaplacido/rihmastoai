"""The suggestion hub (F2, FR-FIX1): every area's fixes in one ranked list, so a person gets one "do this first",
not one list per page.

``suggest(factory, project=None)`` reads the fixes every area's provider says now (kernel/fixes.py), keeps one fix
per project and cause (two areas that both see a CI link missing on the same project offer one fix there: the
first in rank keeps the project), and ranks them: priority first (P1 a real failure, then P2 a gap that hides one,
then P3 an improvement), then reach (the fix that mends more projects at once), then its id, so the order is the
same on every read. Each fix carries its rank and its impact in words ("P1, a real failure, on 3 projects").

The cockpit's "Rihma suggests" panel (cockpit/static/fixes.js), Ask Rihma's "what should I fix first?"
(kernel/fixes_chat.py) and the GET /api/fixes read model all read this one list. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.fixes import PRIORITIES, PRIORITY_WORDS, Fix, areas, collect


def _key(fix: Fix) -> tuple[int, int, str]:
    return PRIORITIES.index(fix.priority), -len(fix.projects), fix.id


def ranked(fixes: list[Fix]) -> list[Fix]:
    """One fix per (project, cause), the first in rank keeping it, most important first."""
    seen: set[tuple[str, str]] = set()
    kept = []
    for fix in sorted(fixes, key=_key):
        mine = [p for p in fix.projects if (p, fix.cause) not in seen]
        seen |= {(p, fix.cause) for p in mine}
        if mine:
            kept.append(fix if mine == fix.projects else fix.only(mine))
    return sorted(kept, key=_key)


def impact(fix: Fix) -> str:
    n = len(fix.projects)
    return f"{fix.priority}, {PRIORITY_WORDS[fix.priority]}, on {n} project{'s' if n != 1 else ''}"


def suggest(factory: Any, project: Any = None, limit: int | None = None) -> list[dict[str, Any]]:
    """The ranked fixes (on one project, when given), each as a dict with its rank and impact."""
    return view(factory, project, limit)["fixes"]


def view(factory: Any, project: Any = None, limit: int | None = None) -> dict[str, Any]:
    """The read model of GET /api/fixes: the ranked fixes, the areas that offer them, and any that could not say."""
    fixes, problems = collect(factory, project)
    rows = [f.as_dict() | {"rank": i + 1, "impact": impact(f)} for i, f in enumerate(ranked(fixes))]
    return {"project": project.pid if project is not None else None, "fixes": rows[:limit] if limit else rows,
            "count": len(rows), "areas": areas(), "problems": problems}


__all__ = ["impact", "ranked", "suggest", "view"]
