"""Every record tab with its own now vs should (FR-TAB1): one generic mechanism, no per-view rewrites.

``compare(project, view)`` reads the tab's records through its reader (kernel/tab_compare_rules.py ``READERS``) and
answers in the scorecard's grid shape, one row (the project) by the tab's columns, so cockpit/static/scorecard.js
``strip`` draws it unchanged and each cell drills to its records. The targets (``TARGETS``) are Rihmasto's shipped
defaults and are said with each strip, with where they come from. A tab with no reader answers ``applies: false``:
its own view already says now vs should (Overview, Health, Assessment, Enforcement, Evidence ...) or it has nothing
to compare. Not measured is never failed or 0. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.scorecard import STATES, Cell, worst
from kernel.tab_compare_rules import READERS, TARGETS

LABEL = {"questions": "Questions", "assumptions": "Assumptions", "spec": "Spec & contract", "tasks": "Tasks",
         "inbox": "Inbox", "changes": "Changes", "align": "Alignment", "track": "Track", "swarm": "Swarm",
         "graph": "Knowledge graph"}
VIEWS = tuple(READERS)


def compare(project: Any, view: str) -> dict[str, Any]:
    """The tab's strip: its columns, its one row and its line, or ``applies: false`` with why."""
    from kernel.learn import FACTORY_PID

    if view not in READERS:
        return {"applies": False, "view": view, "why": f"the {view or 'unnamed'} tab has no comparison of its own: its "
                "view says how it stands, or it holds nothing to compare", "views": list(VIEWS)}
    if project.pid == FACTORY_PID:
        return {"applies": False, "view": view, "why": "Rihmasto's own records are not compared as a project"}
    try:
        rows = READERS[view](project)
    except Exception as exc:  # noqa: BLE001 - an unreadable record is not measured, said, never a 500
        rows = [("_unread", LABEL[view], Cell("not_measured",
                                              why=f"its records could not be read ({type(exc).__name__})"))]
    cells = {k: c.public() for k, _, c in rows}
    tally: dict[str, int] = {}
    for c in cells.values():
        tally[c["state"]] = tally.get(c["state"], 0) + 1
    target = TARGETS.get(view)
    title = project.meta.get("title") or project.pid
    bad = worst(tally)
    line = (f"{LABEL[view]} now against what it should be: " + ", ".join(
        f"{label} {c.label or STATES[c.state]['word']}" for _, label, c in rows))
    return {"applies": True, "view": view, "label": LABEL[view], "project": project.pid, "line": line,
            "target": {"said": target["why"], "source": "shipped default"} if target else
            {"said": "the area's own scorecard", "source": "its area"},
            "columns": [{"key": k, "label": label, "why": c.why, "focus": False} for k, label, c in rows],
            "rows": [{"project": project.pid, "title": title, "own": False, "cells": cells, "tally": tally,
                      "worst": bad}],
            "states": [{"state": s, **v} for s, v in STATES.items()]}


def worst_cell(got: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The tab's worst problem cell and its column, for Ask Rihma's next step; None when nothing is off."""
    from kernel.scorecard import PROBLEMS, RANK

    if not got.get("applies"):
        return None
    cells = got["rows"][0]["cells"]
    bad = [(c, col) for col in got["columns"] if (c := cells[col["key"]])["state"] in PROBLEMS]
    return min(bad, key=lambda x: RANK[x[0]["state"]]) if bad else None
