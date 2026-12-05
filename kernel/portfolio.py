"""The portfolio matrix (FR-PFL1): every project a person may see, one row each, worst first, answering "which project
needs attention, and how fresh is what I know?".

Read only from what is kept, never scanning: each project's latest scan (kernel/project_scan.py ``latest``), its
ledger and the scorecard's kept cells (kernel/scorecard.py ``recent``). Each row:

- ``scanned``: the scan's id and time, its age in days, its confidence, and whether it is **stale**: older than
  ``STALE_DAYS`` (the status area's rule), or a person acted on the project after it (a signed record newer than
  the scan); a project never scanned says so, and one with no folder here says that instead;
- ``activity``: the scan's 14 days of activity per folder, summed over the folders read (commits, or files changed),
  or None when it was never scanned or read no folder: not measured, never zeros;
- ``open_work``: the scan's cards not done, or None when never scanned;
- ``status``: the scorecard's cells, one per area (each the worst of the area's own), and the row's worst;
- ``readiness``: the project's readiness gaps when that module is there, else None.

``rows`` sorts them worst first: failing, then stale or never scanned, then gaps, then the rest; ``line`` says it in
one sentence. ``scan`` names the projects the status area's scan fix (``status.scan``) would scan (never scanned or
over a week old), applied with one signature through POST /api/fixes/apply, and as ``acted`` the stale ones that fix
leaves out because a person acted after their scan, each scanned on its own (POST /api/projects/{pid}/scan);
``count`` is both, so every stale row is scanned.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

STALE_DAYS = 7
DAYS = 14
OWN_KINDS = ("project_scanned",)     # the scan's own record is not activity after it
PROBLEM_STATES = ("look", "not_measured", "gap")


def _when(stamp: Any) -> dt.datetime | None:
    if not stamp:
        return None
    try:
        return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None


def mark(factory: Any) -> tuple[Any, ...]:
    """What the portfolio is read from changing: each project's ledger and scans, and the day (ages are in days)."""
    out: list[Any] = [str(factory.clock.stamp())[:10]]
    for p in factory.projects():
        for path in (p.path("ledger.jsonl"), p.path("scans"), p.path("project.json")):
            try:
                out.append((p.pid, path.name, path.stat().st_mtime_ns))
            except OSError:
                out.append((p.pid, path.name, None))
    return tuple(out)


def visible(factory: Any, may_see: Callable[[str], bool] | None = None) -> list[Any]:
    """The projects a person may see here: not archived, not Rihmasto's own, and allowed by access when enforced."""
    return [p for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived")
            and (may_see is None or may_see(p.pid))]


def activity(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """The scan's daily activity summed over the folders it read; None when none was read (not measured)."""
    read = [(r.get("activity") or {}) for r in (doc or {}).get("roots") or []]
    read = [a for a in read if a.get("here") and isinstance(a.get("daily"), list)]
    if not read:
        return None
    daily = [0] * DAYS
    for a in read:
        for i, n in enumerate(a["daily"][-DAYS:]):
            daily[DAYS - len(a["daily"][-DAYS:]) + i] += int(n or 0)
    units = {str(a.get("unit") or "changes") for a in read}
    return {"daily": daily, "unit": units.pop() if len(units) == 1 else "changes", "recent": sum(daily[-7:]),
            "folders": len(read)}


def acted_after(project: Any, at: str) -> str | None:
    """When a person last acted on the project after ``at`` (a signed ledger record), or None."""
    try:
        records = project.ledger().records()
    except (OSError, ValueError):
        return None
    for r in reversed(records):
        ev = (r or {}).get("event") or {}
        when, payload = str(ev.get("at") or ""), ev.get("payload") or {}
        if when <= at:
            return None
        if ev.get("kind") not in OWN_KINDS and payload.get("person") and payload.get("persona"):
            return when
    return None


def scanned(project: Any, doc: dict[str, Any] | None, now: dt.datetime) -> dict[str, Any]:
    """How fresh the picture of the project is, and why it is stale when it is."""
    from kernel import project_scan

    if doc is None:
        here = bool(project_scan.readable(project))
        return {"id": None, "at": None, "age_days": None, "confidence": "none", "stale": False, "never": here,
                "no_folder": not here, "why": "never scanned" if here else "no folder on this computer to scan"}
    at = str(doc.get("at") or "")
    t = _when(at)
    age = (now - t).days if t else None
    after = acted_after(project, at) if at else None
    old = age is not None and age > STALE_DAYS
    why = (f"scanned {age} days ago (over {STALE_DAYS})" if old else
           f"a person acted on it on {after[:10]}, after the scan" if after else f"scanned {age} day(s) ago")
    return {"id": doc.get("id"), "at": at, "age_days": age, "confidence": project_scan.confidence(at, now),
            "stale": bool(old or after), "never": False, "no_folder": False, "acted_after": after, "why": why}


def open_work(doc: dict[str, Any] | None) -> int | None:
    if doc is None:
        return None
    counts = doc.get("counts") or {}
    return max(0, sum(int(v or 0) for v in counts.values()) - int(counts.get("done") or 0))


def _readiness(project: Any) -> Any:
    try:
        from kernel import project_readiness  # type: ignore[attr-defined]
    except ImportError:
        return None
    gaps = getattr(project_readiness, "gaps", None)
    try:
        return gaps(project) if callable(gaps) else None
    except (OSError, ValueError, KeyError):
        return None


def _rank(row: dict[str, Any]) -> tuple[int, str]:
    worst = row["worst"]
    s = row["scanned"]
    level = 0 if worst == "failing" else 1 if s["stale"] or s["never"] else 2 if worst in PROBLEM_STATES else 3
    return level, str(row["title"]).lower()


def _row(project: Any, cells: dict[str, Any], worst: str, now: dt.datetime) -> dict[str, Any]:
    from kernel import project_scan

    doc = project_scan.latest(project)
    return {"project": project.pid, "title": project.meta.get("title") or project.pid,
            "href": f"#/p/{project.pid}/overview", "scanned": scanned(project, doc, now), "activity": activity(doc),
            "open_work": open_work(doc), "status": cells, "worst": worst, "readiness": _readiness(project)}


def _score(factory: Any, persona: str | None) -> dict[str, Any]:
    from kernel import scorecard

    try:
        return scorecard.recent(factory, persona=persona)
    except (OSError, ValueError, KeyError, RuntimeError):
        return {"columns": [], "rows": []}


def wants_scan(factory: Any, pids: list[str]) -> list[str]:
    """The projects the status area's scan fix would scan (never scanned, or over a week old), among ``pids``."""
    from kernel import status_area

    fixes = status_area.scan_fixes(factory)
    return [p for p in (fixes[0].projects if fixes else []) if p in pids]


def rows(factory: Any, persona: str | None = None, may_see: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """The portfolio: one row per visible project, worst first, with the scorecard's columns and one sentence."""
    now = factory.clock.now()
    shown = visible(factory, may_see)
    score = _score(factory, persona)
    by_pid = {r["project"]: r for r in score.get("rows") or []}
    out = [_row(p, (by_pid.get(p.pid) or {}).get("cells") or {}, (by_pid.get(p.pid) or {}).get("worst") or "na", now)
           for p in shown]
    out.sort(key=_rank)
    pids = [r["project"] for r in out]
    scan = wants_scan(factory, pids)
    acted = [r["project"] for r in out if r["scanned"]["stale"] and r["project"] not in scan]
    return {"at": factory.clock.stamp(), "days": DAYS, "stale_days": STALE_DAYS, "rows": out,
            "columns": score.get("columns") or [], "line": line(out),
            "scan": {"fix": "status.scan", "projects": scan, "acted": acted, "count": len(scan) + len(acted)}}


COUNTED = (("never scanned", lambda r: r["scanned"]["never"]), ("stale", lambda r: r["scanned"]["stale"]),
           ("failing", lambda r: r["worst"] == "failing"),
           ("with gaps or not measured", lambda r: r["worst"] in PROBLEM_STATES),
           ("with no folder here", lambda r: r["scanned"]["no_folder"]))


def line(found: list[dict[str, Any]]) -> str:
    """'15 projects: 3 never scanned, 2 stale, 1 failing, 4 with gaps'."""
    if not found:
        return "No project to show yet: add or adopt one."
    counts = [(len(list(filter(test, found))), words) for words, test in COUNTED]
    said = [f"{n} {w}" for n, w in counts if n]
    head = f"{len(found)} project{'s' if len(found) != 1 else ''}"
    return f"{head}: " + (", ".join(said) if said else "every picture is fresh and nothing fails") + "."


__all__ = ["DAYS", "STALE_DAYS", "acted_after", "activity", "line", "mark", "open_work", "rows", "scanned", "visible",
           "wants_scan"]
