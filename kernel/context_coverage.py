"""Knowledge coverage across projects (FR-CTX2-AC-4, docs/guides/context-and-data.md).

The Data and context page had one grid of projects x sources, scored for freshness. ``coverage(factory, persona)``
answers the next question: for each project, does each kind of its knowledge reach the agents that need it?

- **columns**: eight condensed kinds (goal, code, rules for AI tools, own plans, spec and tasks, decisions and
  questions, checks and findings, integrations), then **fresh** (kernel/data_sources.py: fresh, behind N or stale
  N) and **ledger** (its chain intact, or broken where);
- **rows**: one per active project (an archived one only when asked), the most gaps first;
- **a cell** is the worst over the packs that need its kinds (kernel/context_reach.py), in the scorecard's words:
  ``ok`` given, ``look`` given but cut, ``gap`` held but not given, ``na`` not needed or nothing held (never a gap),
  ``not_measured`` the packs that need it cannot be built yet. Each cell's evidence is the project's reach row,
  ``#/p/<pid>/context?reach=<kind>``;
- **tiles**: projects with gaps, projects with stale sources, ledgers intact (n of m) and the disk kept.

Each project's row is kept (kernel/kept_answers.py ``Kept``, marked with ``project_mark``) as Context health keeps
its audits, so fifteen projects load from what was kept. A project not measured yet is measured in the background
(``refreshing``); ``wait`` measures it now (Ask Rihma). A confidential project's row says counts only. Reading
writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import context_reach_kinds as rk
from kernel.data_sources import plural as _n
from kernel.kept_answers import Kept

COLUMNS: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("goal", "Goal", ("goal",), ("business_owner", "product_owner")),
    ("code", "Code", ("code",), ("developer",)),
    ("conventions", "Rules for AI tools", ("conventions",), ("developer", "ai_architect")),
    ("own_plans", "Own plans", ("own_plans",), ("product_owner", "ai_architect")),
    ("spec_tasks", "Spec and tasks", ("spec", "tasks"), ("product_owner", "developer")),
    ("decisions_questions", "Decisions and questions", ("decisions", "questions"), ("business_owner",)),
    ("checks_findings", "Checks and findings", ("checks", "findings"), ("developer", "it", "end_user")),
    ("integrations", "Integrations", ("integrations",), ("it",)),
)
EXTRA = (("fresh", "Fresh", ("it", "operations")), ("ledger", "Ledger", ("compliance", "it")))
WORST = ("held", "cut", "unbuilt", "given")       # worst first, over the packs that need a kind
STATE = {"held": "gap", "cut": "look", "unbuilt": "not_measured", "given": "ok"}
WORD = {"held": "held, not given", "cut": "given, cut", "unbuilt": "not built yet", "given": "given"}
KEPT = Kept("knowledge coverage", fresh_s=300.0, size=512)
STATE_WORDS = (("ok", "given", "check-circle"), ("look", "given, cut", "eye"), ("gap", "held, not given", "plus"),
               ("not_measured", "not built yet", "dashed"), ("na", "not needed", ""), ("failing", "broken", "x-circle"))


def _na(states: list[tuple[str, str, str]], href: str) -> dict[str, Any]:
    """No agent that needs the kind lacks it or is given it: none held, or no agent needs it."""
    none = bool(states) and all(st in ("none", "na") for _, _, st in states)
    return {"state": "na", "label": "none held" if none else "not needed", "evidence_href": href,
            "why": "the records hold none of it yet" if none else "no agent needs it", "count": None}


def _cell(pid: str, key: str, kinds: tuple[str, ...], r: dict[str, Any], secret: bool) -> dict[str, Any]:
    href = f"#/p/{pid}/context?reach={kinds[0]}"
    states = [(k, p, c["state"]) for k in kinds for p, c in r["cells"][k].items()
              if rk.NEEDS.get(p, {}).get(k) == rk.NEEDED]
    worst = next((s for s in WORST if any(st == s for _, _, st in states)), None)
    if worst is None:
        return _na(states, href)
    held = sum(x["held"]["count"] for x in r["kinds"] if x["kind"] in kinds)
    packs = sorted({r_label(r, p) for k, p, st in states if st == worst})
    names = "" if secret else f": {', '.join(packs[:3])}"
    why = {"held": f"{_n(held, 'item')} held but not given to {_n(len(packs), 'agent')} that need it{names}",
           "cut": f"given but cut to fit for {_n(len(packs), 'agent')}{names}",
           "unbuilt": f"{_n(len(packs), 'agent')} that need it are not built yet{names}",
           "given": f"given to every agent that needs it ({_n(held, 'item')} held)"}[worst]
    return {"state": STATE[worst], "label": WORD[worst], "why": why, "evidence_href": href,
            "count": len(packs) if worst == "held" else None}


def r_label(r: dict[str, Any], pack_id: str) -> str:
    return next((p["label"] for p in r["packs"] if p["id"] == pack_id), pack_id)


def _fresh(project: Any) -> dict[str, Any]:
    from kernel import data_sources

    rows = data_sources.sources(project)
    lv = data_sources.worst_level(rows)
    behind = [r for r in rows if r.get("behind")]
    stale = [r for r in rows if r["column"] and r["state"] in ("look", "gap") and r["id"] != "ledger"]
    href = f"#/p/{project.pid}/context?lanes=1"
    if lv is None:
        return {"state": "na", "label": "built here", "why": "nothing to read again: built here, or no code yet",
                "evidence_href": href, "count": None}
    if behind:
        return {"state": "look", "label": f"behind {len(behind)}", "count": len(behind), "evidence_href": href,
                "why": "read before new code came: " + ", ".join(r["plain"].lower() for r in behind[:3])}
    if stale:
        return {"state": "look" if lv != "none" else "gap", "label": f"stale {len(stale)}", "count": len(stale),
                "evidence_href": href, "why": "old or missing: " + ", ".join(f"{r['plain'].lower()} {r['cell']}"
                                                                              for r in stale[:3])}
    return {"state": "ok", "label": "fresh", "why": "every source read and current", "evidence_href": href,
            "count": None}


def _ledger(project: Any) -> dict[str, Any]:
    check = project.ledger().verify()
    href = f"#/p/{project.pid}/ledger"
    if check.intact:
        return {"state": "ok", "label": "intact", "why": "its record of events holds, checked now",
                "evidence_href": href, "count": None}
    return {"state": "failing", "label": f"broken at {check.broken_seq}", "evidence_href": href, "count": None,
            "why": f"its record of events breaks at record {check.broken_seq}: restore that file from a backup"}


def row(factory: Any, project: Any) -> dict[str, Any]:
    """One project's row, measured now (from its kept packs)."""
    from kernel import context_reach
    from kernel.confidential import confidential
    from kernel.context_map import size_of

    r = context_reach.reach(factory, project, persona=None)
    secret = confidential(project)
    cells = {key: _cell(project.pid, key, kinds, r, secret) for key, _, kinds, _ in COLUMNS}
    cells["fresh"] = _fresh(project)
    cells["ledger"] = _ledger(project)
    gaps = [{"kind": g["kind"], "label": g["label"], "packs": [] if secret else g["labels"],
             "count": len(g["packs"]), "held": g["held"]["count"]} for g in r["gaps"]]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "cells": cells,
            "gaps": gaps, "gap_count": sum(1 for c in cells.values() if c["state"] == "gap"),
            "stale": cells["fresh"]["state"] in ("look", "gap"), "intact": cells["ledger"]["state"] == "ok",
            "bytes": size_of(project.dir)[0], "archived": bool(project.meta.get("archived")),
            "confidential": secret, "own": False}


def _placeholder(project: Any) -> dict[str, Any]:
    nm = {"state": "not_measured", "label": "measuring", "why": "being measured now: it shows in a moment",
          "evidence_href": f"#/p/{project.pid}/context", "count": None}
    keys = [c[0] for c in COLUMNS] + [e[0] for e in EXTRA]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid,
            "cells": dict.fromkeys(keys, nm), "gaps": [], "gap_count": 0, "stale": False, "intact": None,
            "bytes": None, "archived": bool(project.meta.get("archived")),
            "confidential": bool(project.meta.get("confidential")), "own": False, "measuring": True}


def _kept_row(factory: Any, project: Any, wait: bool) -> tuple[dict[str, Any], Any]:
    from kernel import kept_answers

    key = (str(factory.home), project.pid)
    mark = kept_answers.project_mark(project)

    def make() -> dict[str, Any]:
        return row(factory, project)

    got = KEPT.peek(key)
    if wait or (got is not None and got.mark == mark):
        got = KEPT.get(key, mark, make, stale_ok=True)
        return got.value, got
    kept_answers.refresh(KEPT, key, mark, make)        # cold, or its records changed: measured in the background
    return (dict(got.value) if got is not None else _placeholder(project)), None


def columns(persona: str | None) -> list[dict[str, Any]]:
    cols = [(k, label, ps) for k, label, _, ps in COLUMNS] + list(EXTRA)
    first = [c for c in cols if persona and persona in c[2]]
    return [{"key": k, "label": label, "focus": (k, label, ps) in first,
             "why": f"whether {label.lower()} reaches the agents that need it" if k not in ("fresh", "ledger") else
             ("how fresh its sources are" if k == "fresh" else "whether its record of events holds")}
            for k, label, ps in first + [c for c in cols if c not in first]]


def _tiles(measured: list[dict[str, Any]], archived: bool) -> list[dict[str, Any]]:
    with_gaps = sum(1 for r in measured if r["gaps"])
    stale = sum(1 for r in measured if r["stale"])
    intact = sum(1 for r in measured if r["intact"])
    kept_bytes = sum(int(r["bytes"] or 0) for r in measured)
    return [{"key": "gaps", "label": "Projects with gaps", "value": with_gaps, "of": len(measured)},
            {"key": "stale", "label": "Projects with stale sources", "value": stale, "of": len(measured)},
            {"key": "ledgers", "label": "Ledgers intact", "value": intact, "of": len(measured),
             "note": None if archived else "archived projects not checked unless asked"},
            {"key": "disk", "label": "Disk kept", "value": kept_bytes, "unit": "bytes"}]


def _projects(factory: Any, archived: bool) -> list[Any]:
    """The projects of the grid: active ones, the archived too when asked (never Rihmasto's own)."""
    return [p for p in factory.projects(archived=archived) if not p.pid.startswith("_")
            and (archived or not p.meta.get("archived"))]


def coverage(factory: Any, persona: str | None = None, archived: bool = False, *, wait: bool = False) -> dict[str, Any]:
    """The coverage grid and its tiles (see the module's notes). Writes nothing."""
    from kernel.kept_answers import stamp_now

    kept = [_kept_row(factory, p, wait) for p in _projects(factory, archived)]
    rows = sorted((value for value, _ in kept), key=lambda r: (-r["gap_count"], -len(r["gaps"]), r["title"].lower()))
    gots = [got for _, got in kept if got is not None]
    cold = len(kept) - len(gots)
    measured = [r for r in rows if not r.get("measuring")]
    with_gaps = [r for r in measured if r["gaps"]]
    return {"area": "coverage", "columns": columns(persona), "rows": rows, "tiles": _tiles(measured, archived),
            "line": line(measured, with_gaps, cold), "persona": persona, "archived": archived,
            "measured_at": min((g.measured_at for g in gots), default=stamp_now()),
            "refreshing": bool(cold) or any(g.stale for g in gots),
            "states": [{"state": s, "word": w, "icon": i} for s, w, i in STATE_WORDS]}


def line(measured: list[dict[str, Any]], with_gaps: list[dict[str, Any]], cold: int) -> str:
    if not measured and not cold:
        return "No project yet: bring one in, and what each agent knows of it shows here."
    if not measured:
        return f"Measuring {_n(cold, 'project')} now: the grid fills in as each is read."
    said = (f"{_n(len(with_gaps), 'project')} of {len(measured)} with knowledge held but not given where needed"
            if with_gaps else f"every one of {_n(len(measured), 'project')} gives its agents what they need")
    worst = with_gaps[0] if with_gaps else None
    if worst is not None:
        said += f"; the most in {worst['title']} ({', '.join(g['label'].lower() for g in worst['gaps'][:3])})"
    return said + (f"; {_n(cold, 'project')} still being measured" if cold else "") + "."


__all__ = ["COLUMNS", "KEPT", "columns", "coverage", "row"]
