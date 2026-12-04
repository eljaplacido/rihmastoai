"""Insights' "Now vs should" by perspective (FR-INS2-AC-2): security, CI/CD, maintenance, compliance, architecture,
the project's own tests, its infrastructure and its spec and trace, across projects or across one project's code
areas.

The owner asked for how things stand now against what they should be, "in which area and how". The scorecard's
aggregate (kernel/scorecard.py, Insights' "By area") answers it per area of the cockpit (Health, Swarm, Data...);
this answers it per perspective a person judges a system by:

- ``PERSPECTIVES`` in a fixed order, ``FIRST`` the order per lens (a business owner reads security and compliance
  first, a developer tests, CI/CD and maintenance, IT the infrastructure and CI/CD...);
- ``matrix(factory, project=None, persona=None)``: across projects, one row per project, worst first; inside a
  project, the whole project's row and then its code areas (``areas.json``: the 12 with most files, and every area
  an assessment finding points into, placed by the longest area that is a prefix of the finding's file). Each row
  has its 30-day commits (and the last 7 days') when the history was read, and its worst state;
- each cell from the perspective's own records (kernel/insights/matrix_cells.py), with its reason, a cockpit link to
  its evidence, Rihma's fix when there is one and the operation that sets it up. A perspective never set up is
  "not set up" (gap); what cannot be attributed to an area is not applicable, with why; not measured is never 0.

Reading only: nothing here writes a file.
"""

from __future__ import annotations

from typing import Any

from kernel import scorecard
from kernel.insights import matrix_cells as mc

PERSPECTIVES: tuple[tuple[str, str], ...] = (
    ("security", "Security"), ("cicd", "CI/CD"), ("maintenance", "Maintenance"), ("compliance", "Compliance"),
    ("architecture", "Architecture"), ("tests", "Own tests"), ("infra", "Infra / IT"), ("trace", "Spec & trace"))
FIRST: dict[str, tuple[str, ...]] = {
    "business_owner": ("security", "compliance"), "product_owner": ("trace", "tests"),
    "developer": ("tests", "cicd", "maintenance"), "it": ("infra", "cicd"), "operations": ("infra", "tests"),
    "compliance": ("compliance", "security", "trace"), "end_user": ("tests", "trace"),
    "ai_architect": ("architecture", "trace")}
FIRST_OF = {"concept_evaluator": "business_owner", "stakeholder": "business_owner"}
TOP_AREAS = 12
LABELS = dict(PERSPECTIVES)


def first(persona: str | None) -> tuple[str, ...]:
    p = str(persona or "business_owner")
    return FIRST.get(p) or FIRST[FIRST_OF.get(p, "business_owner")]


def columns(persona: str | None) -> list[dict[str, Any]]:
    """The eight perspectives, the persona's first in its own order, then the rest in the fixed order."""
    lead = first(persona)
    keys = list(lead) + [k for k, _ in PERSPECTIVES if k not in lead]
    return [{"key": k, "label": LABELS[k], "focus": k in lead,
             "personas": [p for p, ks in FIRST.items() if k in ks]} for k in keys]


def _commits(activity: dict[str, Any], area: str | None = None) -> dict[str, Any] | None:
    """The commits of the last 30 days and of the last 7 (the whole project's, each commit once; or one area's)."""
    from kernel.insights_facts import distinct_commits

    if not activity.get("measured"):
        return None
    if area is None:
        return {"days_30": distinct_commits(activity, "30"), "days_7": distinct_commits(activity, "7")}
    wins = activity.get("windows") or {}
    count = {d: next((int(a.get("commits") or 0) for a in wins.get(d) or [] if a.get("area") == area), 0)
             for d in ("30", "7")}
    return {"days_30": count["30"], "days_7": count["7"]}


class _Read:
    """What one project's cells read once: its latest assessment, whether it has code, and Rihma's fixes."""

    def __init__(self, project: Any, fixes: list[dict[str, Any]]) -> None:
        from kernel import health_causes, insights_facts

        self.project, self.fixes = project, fixes
        self.record = insights_facts.latest_assessment(project)
        self.has_code = health_causes.has_code(project)

    def whole(self, key: str) -> dict[str, Any]:
        if key in mc.ASSESSED:
            return mc.assessed(self.project, self.record, key, LABELS[key], fixes=self.fixes, has_code=self.has_code)
        if key == "tests":
            return mc.tests(self.project, fixes=self.fixes, has_code=self.has_code)
        if key == "infra":
            return mc.infra(self.project, fixes=self.fixes)
        return mc.trace(self.project, fixes=self.fixes, has_code=self.has_code)

    def area(self, key: str, area: str, areas: list[str], whole: dict[str, Any]) -> dict[str, Any]:
        if key in mc.ASSESSED:
            if whole["state"] in ("gap", "na"):
                return whole
            return mc.assessed(self.project, self.record, key, LABELS[key], fixes=self.fixes,
                               has_code=self.has_code, area=area, areas=areas)
        if key == "tests":
            return mc.tests_area(self.project, area, whole)
        if key == "infra":
            got = mc.infra_area(self.project, area)
            return got | {"fix": whole.get("fix")} if got["state"] == "gap" else got   # the project's own IT fix
        return mc.trace_area(self.project, area)


def _safe(read: Any, *args: Any) -> dict[str, Any]:
    """A cell, or unavailable with what failed: one unreadable record never takes the matrix down."""
    try:
        return read(*args)
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        pid = getattr(args[0], "pid", None) if args else None
        return mc.cell("unavailable", ev=f"#/p/{pid}/insights" if pid else "#/insights",
                       reason=f"could not be read ({type(exc).__name__}): nothing here means zero")


def _row(key: str, label: str, kind: str, link: str, cells: dict[str, dict[str, Any]],
         commits: dict[str, Any] | None, project: str) -> dict[str, Any]:
    states = [c["state"] for c in cells.values() if c["state"] != "na"]
    tally: dict[str, int] = {}
    for s in states:
        tally[s] = tally.get(s, 0) + 1
    return {"key": key, "label": label, "kind": kind, "href": link, "project": project, "title": label,
            "commits_30": commits, "worst": scorecard.worst(states), "tally": tally, "own": False, "cells": cells}


def _project_row(read: _Read, keys: list[str], persona: str | None) -> dict[str, Any]:
    p = read.project
    cells = {k: _safe(read.whole, k) for k in keys}
    activity = ((p.read("areas.json", None) or {}).get("activity")) or {}
    lens = f"?lens={persona}" if persona else ""
    return _row(p.pid, str(p.meta.get("title") or p.pid), "project", f"#/p/{p.pid}/insights{lens}", cells,
                _commits(activity), p.pid)


def area_names(project: Any, record: dict[str, Any] | None) -> list[str]:
    """Its code areas: the 12 with most files, then every other area an assessment finding points into."""
    got = project.read("areas.json", None) or {}
    every = [str(a["area"]) for a in got.get("areas") or [] if a.get("area")]
    top = every[:TOP_AREAS]
    found = {mc.place(every, f) for c in (record or {}).get("checks") or []
             if c.get("verdict") == "failed" and (f := mc.evidence_file(c))}
    return top + sorted(a for a in found if a and a not in top)


def _area_rows(read: _Read, keys: list[str], whole: dict[str, Any]) -> list[dict[str, Any]]:
    p = read.project
    every = area_names(p, read.record)
    activity = ((p.read("areas.json", None) or {}).get("activity")) or {}
    rows = []
    for a in every:
        cells = {k: _safe(read.area, k, a, every, whole["cells"][k]) for k in keys}
        rows.append(_row(f"{p.pid}:{a}", a, "area", f"#/p/{p.pid}/overview", cells, _commits(activity, a), p.pid))
    return rows


def _line(rows: list[dict[str, Any]], kind: str) -> str:
    if not rows:
        return "No project to compare yet."
    counts = {s: sum(1 for r in rows if r["worst"] == s) for s in scorecard.PROBLEMS}
    said = ", ".join(f"{n} {scorecard.STATES[s]['word']}" for s, n in counts.items() if n)
    what = "project" if kind == "project" else "row"
    head = f"{len(rows)} {what}{'s' if len(rows) != 1 else ''} by perspective"
    if said:
        return f"{head}: {said}"
    empty = unmeasured({"rows": rows, "columns": [{"key": k} for k in rows[0]["cells"]]})
    if empty is not None:
        return f"{head}: nothing measured yet, so nothing is said to be fine ({empty['cell']['reason']})"
    return f"{head}: everything measured is as it should be"


def _fixes(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import fixes_hub

    try:
        return fixes_hub.suggest(factory, project)
    except (OSError, KeyError, ValueError, TypeError):
        return []


def matrix(factory: Any, project: Any = None, persona: str | None = None) -> dict[str, Any]:
    """Perspectives by project (across every project the person may see), or by code area inside one project."""
    cols = columns(persona)
    keys = [c["key"] for c in cols]
    fixes = _fixes(factory, project)
    if project is not None:
        read = _Read(project, fixes)
        whole = _project_row(read, keys, persona)
        rows = [whole] + _area_rows(read, keys, whole)
        return {"scope": "project", "project": project.pid, "columns": cols, "rows": rows,
                "line": _line(rows, "area"), "persona": persona}
    projects = [p for p in factory.projects() if not p.pid.startswith("_")]
    rows = [_project_row(_Read(p, fixes), keys, persona) for p in projects]
    rows.sort(key=lambda r: (scorecard.RANK[r["worst"]], r["label"].lower()))
    return {"scope": "factory", "project": None, "columns": cols, "rows": rows, "line": _line(rows, "project"),
            "persona": persona}


def worst_cells(m: dict[str, Any], key: str | None = None, row: str | None = None) -> list[dict[str, Any]]:
    """The cells to act on, worst first: of one perspective (``key``), of one row (``row``), or every one."""
    out = [o for o in _picked(m, key, row) if o["cell"]["state"] in scorecard.PROBLEMS]
    return sorted(out, key=lambda o: (scorecard.RANK[o["cell"]["state"]], -(o["cell"]["count"] or 0)))


def _picked(m: dict[str, Any], key: str | None, row: str | None) -> list[dict[str, Any]]:
    """The cells of one perspective (``key``), of one row (``row``), or every one, each with its row and column."""
    return [{"row": r, "column": c, "cell": r["cells"][c["key"]]} for r in m["rows"]
            if row is None or r["key"] == row or r["label"].lower() == row.lower()
            for c in m["columns"] if key is None or c["key"] == key]


def unmeasured(m: dict[str, Any], key: str | None = None, row: str | None = None) -> dict[str, Any] | None:
    """When no cell (of one perspective, of one row, or of the matrix) is measured ok: the first one with a reason
    (not applicable, unavailable...) to say instead of 'as it should be'. None when some cell is measured ok."""
    picked = _picked(m, key, row)
    if not picked or any(o["cell"]["state"] == "ok" for o in picked):
        return None
    return next((o for o in picked if o["cell"].get("reason")), picked[0])


__all__ = ["FIRST", "PERSPECTIVES", "area_names", "columns", "first", "matrix", "unmeasured", "worst_cells"]
