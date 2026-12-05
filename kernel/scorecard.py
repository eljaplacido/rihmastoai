"""The scorecard (FR-SCO1): how each project stands now against what it should have, in one vocabulary for every area.

The owner asked to "compare how things are now versus what should be improved, in which area and how". Each area
of the cockpit (Health, Automations, the Square's signals, the agent swarm, Data and context, ...) answers that
question for its own columns, and they all answer it with the same cell:

- ``state``: one of ``STATES`` below: ok, failing, look (needs a look), not_measured, gap (should be there and
  is not), suggested, paused, unavailable (cannot be had here, with why) or na (does not apply);
- ``count``: the number behind it, when there is one (11 failed, 3 found), never a zero standing for "unknown";
- ``label``: the few words shown in the cell ("11 failed", "2 of 5");
- ``why``: one plain sentence, the cell's reason;
- ``evidence_href``: where the evidence is, a cockpit link (``#/p/<pid>/<view>``) that a click on the cell opens;
- ``fix``: the id of the fix that would move the cell towards ok (kernel/fixes.py), or none.

An area registers a ``Provider``: ``columns(project)`` names what the area measures on that project (an empty list
when the area does not apply to it), ``cells(project)`` measures them. ``grid`` reads every visible project, or one,
through one area or all of them. With one area the columns are that area's own; with none each area is one column,
its cell the worst of the area's cells, so Insights' "Now vs should", the projects list, a project's Overview and
Home read the areas' own verdicts and never compute a second, different one.

Reading only: nothing here writes a file. A provider that fails on a project gives that project's cells as
unavailable with the reason, so one unreadable record never takes the grid down.
"""

from __future__ import annotations

import importlib
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode

# Each state: the word a person reads, the icon the cockpit draws (cockpit/static/index.html), and its rank,
# worst first: a row or an area's summary takes the worst state its cells have.
STATES: dict[str, dict[str, str]] = {
    "failing": {"word": "failing", "icon": "x-circle", "tone": "critical"},
    "look": {"word": "needs a look", "icon": "eye", "tone": "warning"},
    "not_measured": {"word": "not measured", "icon": "dashed", "tone": "nm"},
    "gap": {"word": "missing", "icon": "plus", "tone": "gap"},
    "suggested": {"word": "suggested", "icon": "sparkles", "tone": "suggested"},
    "paused": {"word": "paused", "icon": "pause", "tone": "paused"},
    "unavailable": {"word": "unavailable", "icon": "key", "tone": "neutral"},
    "ok": {"word": "ok", "icon": "check-circle", "tone": "good"},
    "na": {"word": "not applicable", "icon": "", "tone": "na"},
}
RANK = {state: n for n, state in enumerate(STATES)}
PROBLEMS = ("failing", "look", "not_measured", "gap")   # what a person is asked to look at, in that order
MAX_WHY = 300


@dataclass(frozen=True)
class Cell:
    """One project against one column: its state and the number, reason, evidence and fix behind it."""

    state: str
    count: int | None = None
    label: str = ""
    why: str = ""
    evidence_href: str | None = None
    fix: str | None = None

    def __post_init__(self) -> None:
        if self.state not in STATES:
            raise ValueError(f"a cell's state is one of {', '.join(STATES)}, got {self.state!r}")
        if self.count is not None and (isinstance(self.count, bool) or not isinstance(self.count, int)
                                       or self.count < 0):
            raise ValueError(f"a cell's count is a whole number 0 or more, or none, got {self.count!r}")
        if self.evidence_href is not None and not str(self.evidence_href).startswith("#/"):
            raise ValueError(f"a cell's evidence is a cockpit link (#/...), got {self.evidence_href!r}")

    def public(self) -> dict[str, Any]:
        return {"state": self.state, "count": self.count, "label": self.label or STATES[self.state]["word"],
                "why": self.why[:MAX_WHY], "evidence_href": self.evidence_href, "fix": self.fix}


@dataclass(frozen=True)
class Column:
    """What an area measures: its key, its heading, what it means, and the personas who look at it first."""

    key: str
    label: str
    why: str = ""
    personas: tuple[str, ...] = ()


@dataclass(frozen=True)
class Provider:
    """An area's scorecard: its columns on a project and its cells there.

    ``href(pid)``, when given, is the area's own page for the project (its matrix or strip), where the area's
    summary cell leads."""

    area: str
    title: str
    columns: Callable[[Any], list[Column]]
    cells: Callable[[Any], dict[str, Cell]]
    href: Callable[[str], str] | None = None
    personas: tuple[str, ...] = field(default=())


# The areas' providers, each a module with a ``PROVIDER``, imported when a grid is first asked for. Each area adds
# its own line between its two markers and nowhere else (the F0 blocks), so areas built side by side merge cleanly.
AREAS: dict[str, str] = {}
# >>> health: Health and incidents: checks, causes, the health map
AREAS["health"] = "kernel.scorecard_checks"
# <<< health
# >>> automations: Automations: runs, coverage, suggestions
AREAS["automations"] = "kernel.automation_score"   # what each project runs by itself, now vs should (FR-AUM1)
# <<< automations
# >>> signals: the Delivery square's signals and their sources
AREAS["signals"] = "kernel.signal_scorecard"   # where each project's users are heard (FR-SIG1)
# <<< signals
# >>> swarm: the agent swarm: sessions, reach, nudges
AREAS["swarm"] = "kernel.scorecard_swarm"
# <<< swarm
# >>> insights: Insights per persona
AREAS["insights"] = "kernel.insights_scorecard"   # what runs where, and play-tests (FR-INS2)
# <<< insights
# >>> data: Data and context
AREAS["data"] = "kernel.data_scorecard"
# <<< data
# >>> graph: the Knowledge graph
AREAS["graph"] = "kernel.graph_score"   # is each project's knowledge captured (FR-GRV2)
# <<< graph
# >>> status: project status, board and set-up
AREAS["status"] = "kernel.status_area"
# <<< status
# >>> decide: what waits on a decision, and batches on Jobs
AREAS["decide"] = "kernel.decide_score"   # what waits on a person, what Rihma can settle, standing rules (FR-DEC1)
# <<< decide
# >>> connect: connected vs needed (IT): where it lives, code host, models, data integrations
AREAS["connect"] = "kernel.connect_needs"   # FR-CNX1
# <<< connect
# >>> context: the coding agents' context: their rules, drift, who reads what
AREAS["context"] = "kernel.agent_rules_score"   # FR-AGR1
# <<< context
# >>> govern: governance and delivery, now vs should per area (FR-GOV1)
AREAS["govern"] = "kernel.govern_scorecard"
# <<< govern
# >>> deployments: where it already runs, followed (FR-DPL2)
AREAS["deployments"] = "kernel.deploy_score"
# <<< deployments
# >>> agent-connect-hooks: every coding agent's reach, who works now, stuck, cost and where (FR-SWM2)
AREAS["swarm"] = "kernel.scorecard_swarm_more"   # wraps kernel/scorecard_swarm.py's columns, adds its own
# <<< agent-connect-hooks
# >>> readiness: each area now against what the project should have (FR-RDY1-AC-3)
AREAS["readiness"] = "kernel.readiness_score"
# <<< readiness

_REGISTERED: dict[str, Provider] = {}
_LOADED: set[str] = set()
_LOCK = threading.Lock()
_LOADING = threading.Lock()


def register(provider: Provider) -> Provider:
    """Add (or replace) an area's provider; the area's id is its key."""
    if not provider.area or not provider.area.replace("_", "").isalnum():
        raise ValueError(f"an area is a short id of letters, digits and _, got {provider.area!r}")
    with _LOCK:
        _REGISTERED[provider.area] = provider
    return provider


def unregister(area: str) -> None:
    with _LOCK:
        _REGISTERED.pop(area, None)
        _LOADED.add(area)   # an area taken away stays away until registered again


def providers() -> list[Provider]:
    """Every area's provider, in the order of ``AREAS`` and then of registration."""
    with _LOADING:   # two first requests at once both wait for every area to be imported
        for area, module in list(AREAS.items()):
            if area not in _LOADED:
                if area not in _REGISTERED:
                    register(importlib.import_module(module).PROVIDER)
                _LOADED.add(area)
    with _LOCK:
        return list(_REGISTERED.values())


def href(pid: str, view: str, focus: str | None = None, **query: str) -> str:
    """A cockpit link to one of a project's views (cockpit/static/core.js PAGE_ROUTES), as a cell's evidence."""
    out = f"#/p/{quote(pid, safe='')}/{view}" + (f"/{quote(focus, safe='')}" if focus else "")
    kept = {k: v for k, v in query.items() if v not in (None, "")}
    return out + (f"?{urlencode(kept)}" if kept else "")


def _measure(provider: Provider, project: Any) -> tuple[list[Column], dict[str, Cell]]:
    """The area's columns and cells on the project; a failure reads as unavailable, with what failed."""
    try:
        columns = list(provider.columns(project))
        cells = dict(provider.cells(project)) if columns else {}
    except Exception as exc:   # noqa: BLE001 - one project's unreadable record must not take the grid down
        why = f"{provider.title} could not be read on this project ({type(exc).__name__})"
        return [Column("_unread", provider.title)], {"_unread": Cell("unavailable", why=why)}
    for col in columns:
        if col.key not in cells:
            cells[col.key] = Cell("not_measured", why=f"{col.label}: nothing says how this project stands")
    return columns, cells


def worst(states: Iterable[str]) -> str:
    """The worst of the states (``RANK``), or na when there is none."""
    return min(states, key=lambda s: RANK[s], default="na")


def tally(cells: Iterable[Cell]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in cells:
        out[c.state] = out.get(c.state, 0) + 1
    return out


def summary_cell(provider: Provider, pid: str, columns: list[Column], cells: dict[str, Cell]) -> Cell:
    """An area's whole verdict on a project as one cell: its worst state, how many cells are in it and what they
    are, the area's own page as evidence and the first fix among them."""
    if not columns:
        return Cell("na", why=f"{provider.title} does not apply to this project")
    counted = tally(cells.values())
    state = worst(counted)
    bad = [c for c in columns if cells[c.key].state == state]
    parts = ", ".join(f"{n} {STATES[s]['word']}" for s, n in sorted(counted.items(), key=lambda kv: RANK[kv[0]]))
    why = f"{provider.title}, {len(columns)} measured: {parts}"
    if state in PROBLEMS:
        why += f" ({', '.join(c.label for c in bad[:4])}{', ...' if len(bad) > 4 else ''})"
    fix = next((cells[c.key].fix for c in bad if cells[c.key].fix), None)
    evidence = provider.href(pid) if provider.href else (cells[bad[0].key].evidence_href if bad else None)
    label = f"{counted[state]} of {len(columns)}" if state != "ok" else f"{len(columns)} ok"
    return Cell(state, count=counted[state], label=label, why=why, evidence_href=evidence, fix=fix)


def _row(project: Any, cells: dict[str, Cell]) -> dict[str, Any]:
    counted = tally(cells.values())
    return {"project": project.pid, "title": project.meta.get("title") or project.pid,
            "own": project.pid.startswith("_"), "cells": {k: c.public() for k, c in cells.items()},
            "tally": counted, "worst": worst(counted)}


Measure = Callable[[Provider, Any], tuple[list[Column], dict[str, Cell]]]


def _area_rows(provider: Provider, projects: list[Any],
               measure: Measure = _measure) -> tuple[list[Column], list[dict[str, Any]]]:
    """One area's grid: its columns as the union over the projects, in the order they first appear."""
    columns: dict[str, Column] = {}
    rows = []
    for project in projects:
        cols, cells = measure(provider, project)
        cells = dict(cells)
        if not cols:
            continue   # the area does not apply to this project: no row
        for c in cols:
            columns.setdefault(c.key, c)
        rows.append((project, cells))
    out = []
    for project, cells in rows:
        for key, col in columns.items():
            cells.setdefault(key, Cell("na", why=f"{col.label} does not apply to this project"))
        out.append(_row(project, cells))
    return list(columns.values()), out


def _all_rows(chosen: list[Provider], projects: list[Any],
              measure: Measure = _measure) -> tuple[list[Column], list[dict[str, Any]]]:
    """Every area as one column: each cell is that area's summary on the project."""
    columns = [Column(p.area, p.title, f"{p.title}: the worst of its own cells", p.personas) for p in chosen]
    out = []
    for project in projects:
        cells = {}
        for p in chosen:
            cols, area_cells = measure(p, project)
            cells[p.area] = summary_cell(p, project.pid, cols, area_cells)
        out.append(_row(project, cells))
    return columns, out


def _order(columns: list[Column], persona: str | None) -> list[dict[str, Any]]:
    """The columns a persona looks at first lead, the rest keep their order."""
    focus = [c for c in columns if persona and persona in c.personas]
    rest = [c for c in columns if c not in focus]
    return [{"key": c.key, "label": c.label, "why": c.why, "focus": c in focus} for c in focus + rest]


def _sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Worst first: most failing, then needing a look, not measured, missing; Rihmasto's own records last."""
    return (row["own"], *(-row["tally"].get(s, 0) for s in STATES if s not in ("ok", "na")), row["title"].lower())


LINE_WORDS = {"failing": ("failing", "failing"), "look": ("needs a look", "need a look"),
              "not_measured": ("not measured", "not measured"), "gap": ("missing something", "missing something")}


def line(rows: list[dict[str, Any]]) -> str:
    """One sentence for Ask Rihma, Home and What's next: the projects, each counted once by its worst problem, so
    the parts add up to the whole ("16 projects: 2 failing, 12 need a look, 2 with no problem found")."""
    if not rows:
        return "nothing to compare yet: no project, or no area measures one"
    by_worst = {s: sum(1 for r in rows if worst(k for k, v in r["tally"].items() if v) == s) for s in PROBLEMS}
    said = [f"{n} {LINE_WORDS[s][n != 1]}" for s, n in by_worst.items() if n]
    n = sum(1 for r in rows if not r.get("own"))     # Rihmasto's own row is said apart, never as a project (FR-SWO1)
    projects = f"{n} project{'s' if n != 1 else ''}" + (" and Rihmasto itself" if n < len(rows) else "")
    if not said:
        return f"{projects}: everything measured is as it should be"
    rest = len(rows) - sum(by_worst.values())
    return f"{projects}: " + ", ".join(said + ([f"{rest} with no problem found"] if rest else []))


def grid(factory: Any, area: str | None = None, project: str | None = None,
         persona: str | None = None, *, measure: Measure = _measure) -> dict[str, Any]:
    """The scorecard: rows of projects (every visible one, or ``project`` alone) by the columns of ``area``, or by
    one column per area when ``area`` is none. Raises KeyError for an area no provider has, or a project the
    factory does not have (``factory.project``). ``measure`` reads one area on one project (kernel/scorecard_kept.py
    gives one that keeps the cells)."""
    known = {p.area: p for p in providers()}
    if area is not None and area not in known:
        raise KeyError(f"no scorecard area {area!r}; the areas are {', '.join(known) or 'none yet'}")
    projects = [factory.project(project)] if project else list(factory.projects())
    if area is not None:
        columns, rows = _area_rows(known[area], projects, measure)
    else:
        columns, rows = _all_rows(list(known.values()), projects, measure)
    rows.sort(key=_sort_key)
    return {"area": area, "project": project, "persona": persona,
            "areas": [{"area": p.area, "title": p.title} for p in known.values()],
            "columns": _order(columns, persona), "rows": rows, "line": line(rows),
            "tally": {s: sum(r["tally"].get(s, 0) for r in rows) for s in STATES
                      if any(r["tally"].get(s) for r in rows)},
            "states": [{"state": s, **v} for s, v in STATES.items()]}


def recent(factory: Any, area: str | None = None, project: str | None = None, persona: str | None = None, *,
           fresh: bool = False) -> dict[str, Any]:
    """``grid`` for a page, each area's cells on each project kept while that project's records stand
    (kernel/scorecard_kept.py); ``fresh`` measures now. The answer says when its oldest cell was measured
    (``measured_at``)."""
    from kernel import scorecard_kept

    return scorecard_kept.recent(factory, area=area, project=project, persona=persona, fresh=fresh)
