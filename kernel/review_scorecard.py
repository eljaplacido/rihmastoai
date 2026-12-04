"""Now vs when you last looked (FR-REV2-AC-1/2): the scorecard's areas per project, compared with the snapshot the
person's last "Mark all as seen" kept.

- ``snapshot(factory, project)``: {pid: {area: state}}, each area's summary cell on each project (kernel/
  scorecard_kept.py, the cells kept while a project's records stand), compact;
- ``seen(factory, person, project)``: the snapshot kept in the person's latest ``review_done`` (kernel/review.py
  ``marker``), or None before the first;
- ``moves(factory, person, project)``: each area whose state moved since, worst first, with the evidence and the
  fix of its cell now: worse, better, a new problem or resolved. Not measured is never said as failed: a cell that
  becomes measured says "measured now", one no longer measured says "no longer measured".

Reading writes nothing; the snapshot is kept by kernel/review_marks.py ``done`` in its signed record.
"""

from __future__ import annotations

from typing import Any

PROBLEMS = ("failing", "look", "gap")      # what a person is asked to fix (not measured is never one of them)
QUIET = ("ok", "na", "suggested", "paused", "unavailable")
RANK = {"failing": 0, "look": 1, "gap": 2, "not_measured": 3, "suggested": 4, "paused": 5, "unavailable": 6, "ok": 7,
        "na": 8}
DIRECTION_RANK = {"worse": 0, "new_problem": 1, "measured_now": 2, "no_longer_measured": 3, "better": 4,
                  "resolved": 5}


def _grid(factory: Any, project: str | None) -> dict[str, Any]:
    from kernel import scorecard_kept

    return scorecard_kept.recent(factory, project=project)


def snapshot(factory: Any, project: str | None = None, grid: dict[str, Any] | None = None) -> dict[str, dict[str, str]]:
    """Each project's areas and their worst state now: {pid: {area: state}} (Rihmasto's own records left out)."""
    g = grid or _grid(factory, project)
    return {r["project"]: {a: str(c.get("state")) for a, c in (r.get("cells") or {}).items()}
            for r in g.get("rows") or [] if not r.get("own")}


def seen(factory: Any, person: str, project: str | None = None) -> dict[str, dict[str, str]] | None:
    """The snapshot the person's latest review done kept, or None (no review done yet, or one kept before)."""
    from kernel.review import marker

    m = marker(factory, person, project)
    snap = (m or {}).get("scorecard")
    return snap if isinstance(snap, dict) else None


def direction(was: str, now: str) -> str | None:
    """How a cell moved, in words that never call not measured a failure; None when it did not move."""
    if was == now:
        return None
    if now == "not_measured":
        return "no_longer_measured"
    if was == "not_measured":
        return "new_problem" if now in PROBLEMS else "measured_now"
    if now in PROBLEMS and was not in PROBLEMS:
        return "new_problem"
    if was in PROBLEMS and now not in PROBLEMS:
        return "resolved"
    return "worse" if RANK.get(now, 9) < RANK.get(was, 9) else "better"


WHY = {"worse": "got worse", "better": "got better", "new_problem": "is a new problem", "resolved": "is resolved",
       "measured_now": "is measured now", "no_longer_measured": "is no longer measured (not a failure)"}


def _row_moves(r: dict[str, Any], before: dict[str, dict[str, str]], titles: dict[str, str]
               ) -> list[dict[str, Any]]:
    """One project's areas that moved since the snapshot (none for a project added since: nothing to compare)."""
    from kernel.scorecard import STATES

    was_row = before.get(r["project"]) or {}
    out = []
    for area, cell in (r.get("cells") or {}).items():
        now = str(cell.get("state"))
        was = was_row.get(area, "not_measured" if was_row else None)
        d = direction(was, now) if was is not None else None
        if was is None or d is None:
            continue
        out.append({"project": r["project"], "title": r["title"], "area": area,
                    "area_label": titles.get(area, area), "was": was, "now": now,
                    "was_word": STATES.get(was, {}).get("word", was), "now_word": STATES.get(now, {}).get("word", now),
                    "direction": d, "why": cell.get("why") or "", "evidence_href": cell.get("evidence_href"),
                    "fix": cell.get("fix")})
    return out


def moves(factory: Any, person: str, project: str | None = None) -> dict[str, Any]:
    """The areas that moved since the person last looked, worst first; {first: True} before any snapshot."""
    before = seen(factory, person, project)
    if before is None:
        return {"first": True, "rows": [], "said": "First review with the scorecard: nothing to compare yet. Mark it "
                                                   "seen, and the next review says what moved since."}
    g = _grid(factory, project)
    titles = {a["area"]: a["title"] for a in g.get("areas") or []}
    out = [m for r in g.get("rows") or [] if not r.get("own") for m in _row_moves(r, before, titles)]
    out.sort(key=lambda x: (DIRECTION_RANK[x["direction"]], RANK.get(x["now"], 9), x["title"].lower()))
    worse = sum(1 for x in out if x["direction"] in ("worse", "new_problem"))
    better = sum(1 for x in out if x["direction"] in ("better", "resolved"))
    said = (f"{worse} area{'s' if worse != 1 else ''} got worse, {better} got better since you last looked"
            if out else "No area of the scorecard moved since you last looked.")
    return {"first": False, "rows": out, "worse": worse, "better": better, "said": said}


def clause(m: dict[str, Any]) -> str:
    """The headline's clause: "2 areas got worse" (empty when nothing got worse)."""
    n = int(m.get("worse") or 0)
    return f"{n} area{'s' if n != 1 else ''} got worse" if n else ""


__all__ = ["clause", "direction", "moves", "seen", "snapshot"]
