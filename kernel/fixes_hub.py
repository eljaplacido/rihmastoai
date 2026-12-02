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

import time
from typing import Any

from kernel import kept_answers
from kernel.fixes import _PROVIDERS, PRIORITIES, PRIORITY_WORDS, Fix, areas, collect, join

_KEPT = kept_answers.Kept("suggested fixes", size=128)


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


def kept(factory: Any, project: Any = None, *, fresh: bool = False) -> kept_answers.Got:
    """``collect``'s fixes and problems, kept while every project they cover stands (kernel/kept_answers.py,
    FR-PRF1): Health, the projects list, Overview, Agent operations and Insights all ask on every open. Past its
    fresh time a kept answer is served and measured again in the background. A write to a few projects measures
    those projects' fixes now, in place of their old ones (an applied fix is gone at once), and the whole list
    again in the background; the answer keeps the older time it was measured at until then."""
    areas()
    projects = [project] if project is not None else list(factory.projects())
    home = kept_answers.home_mark(factory, automations=True)
    mark = tuple((p.pid, kept_answers.project_mark(p, home)) for p in projects)
    key = (str(factory.home), project.pid if project is not None else None, tuple(sorted(_PROVIDERS.items())))
    whole = (lambda: collect(factory, project))
    before = _KEPT.peek(key) if project is None and not fresh else None
    changed = _changed(before, mark) if before is not None else None
    if changed and before is not None:
        got = _KEPT.keep(key, mark, _patched(factory, before.value, changed), before)
        kept_answers.refresh(_KEPT, key, mark, whole)
        return got
    return _KEPT.get(key, mark, whole, fresh=fresh, stale_ok=True)


def _changed(before: kept_answers.Got, mark: tuple[Any, ...]) -> list[str] | None:
    """The few projects whose records changed since ``before`` was measured; None when it must be measured whole
    (the same answer, projects added or gone, the home's settings changed, many projects changed, or too old)."""
    old, new = dict(before.mark), dict(mark)  # type: ignore[call-overload]
    if old == new or set(old) != set(new) or before.measured_at is None:
        return None
    changed = [pid for pid in new if old[pid] != new[pid]]
    if any(old[pid][-1] != new[pid][-1] for pid in changed) or len(changed) > max(2, len(new) // 4):
        return None
    return changed if time.monotonic() - before.at <= _KEPT.max_s else None


def _patched(factory: Any, before: tuple[list[Fix], list[str]], changed: list[str]) -> tuple[list[Fix], list[str]]:
    """The kept fixes with the changed projects' own fixes read now in place of theirs."""
    have: dict[str, Fix] = {}
    for fix in before[0]:
        rest = [p for p in fix.projects if p not in changed]
        if rest:
            join(have, fix if rest == fix.projects else fix.only(rest))
    problems = list(before[1])
    for pid in changed:
        try:
            found, said = collect(factory, factory.project(pid))
        except KeyError:
            continue
        for fix in found:
            join(have, fix)
        problems += [p for p in said if p not in problems]
    return list(have.values()), problems


def view(factory: Any, project: Any = None, limit: int | None = None) -> dict[str, Any]:
    """The read model of GET /api/fixes: the ranked fixes, the areas that offer them, any that could not say, and
    when they were measured (``measured_at``)."""
    got = kept(factory, project)
    fixes, problems = got.value
    rows = [f.as_dict() | {"rank": i + 1, "impact": impact(f)} for i, f in enumerate(ranked(fixes))]
    return {"project": project.pid if project is not None else None, "fixes": rows[:limit] if limit else rows,
            "count": len(rows), "areas": areas(), "problems": list(problems), "measured_at": got.measured_at,
            "refreshing": got.stale}


__all__ = ["impact", "ranked", "suggest", "view"]
