"""Readiness on the scorecard (FR-RDY1-AC-3): six columns, each a project's level now against what it should have.

A cell is ``ok`` when now is at or above should, ``look`` when one level under, ``gap`` when further under,
``not_measured`` when nothing read the area (with why), and ``na`` when it should have nothing. A cell's fix is the
Health fix that moves it, where one exists (``health.enable.<kind>``). ``table`` is the same comparison as rows for
the cockpit's Readiness card, Ask Rihma and the command line; ``across`` reads every project.
"""

from __future__ import annotations

from typing import Any

from kernel import readiness, readiness_now
from kernel.readiness import AREA_WORD, AREAS, RANK
from kernel.scorecard import Cell, Column, Provider, href

FIX = {"tests": "health.enable.tests", "ci": "health.enable.ci", "security": "health.enable.secrets"}
STEP = {    # the one next step that raises an area, where it is done
    "tests": ("Run its tests in Health", "checks", "health_enable"),
    "ci": ("Read its CI", "checks", "health_enable"),
    "deploy": ("Follow where it runs", "destinations", "deploy_follow"),
    "docs": ("Run the assessment", "assessment", "run_assessment"),
    "security": ("Run the secret scan", "checks", "health_enable"),
    "structure": ("Align its structure", "align", "structure_policy"),
}
PERSONAS = {"tests": ("developer",), "ci": ("developer", "it"), "deploy": ("operations", "it"),
            "docs": ("product_owner",), "security": ("compliance", "it"), "structure": ("developer", "ai_architect")}


def state(now: str | None, should: str) -> str:
    """The cell's state for a level now against the level it should be."""
    if should == "none":
        return "na"
    if now is None:
        return "not_measured"
    short = RANK[should] - RANK[now]
    return "ok" if short <= 0 else "look" if short == 1 else "gap"


def rows(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The six rows: area, now, should, why, where it is set, the cell's state and the next step."""
    should, now = readiness.expected(factory, project), readiness_now.now(project)
    out = []
    for area in AREAS:
        s, n = should[area], now[area]
        st = state(n["level"], s["level"])
        label, view, control = STEP[area]
        out.append({"area": area, "word": AREA_WORD[area], "now": n["level"], "now_why": n["why"],
                    "evidence": n["evidence"], "should": s["level"], "should_means": readiness.meaning(area,
                                                                                                       s["level"]),
                    "why": s["why"], "source": s["source"], "reason": s.get("reason"), "state": st,
                    "next": None if st in ("ok", "na") else {"label": label, "route": href(project.pid, view),
                                                             "control": control, "fix": FIX.get(area)}})
    return out


def table(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import readiness_override as ro

    got = rows(factory, project)
    short = [r for r in got if r["state"] in ("look", "gap")]
    unread = [r for r in got if r["state"] == "not_measured"]
    fam, fam_why = readiness.family(project)
    said = (f"{project.meta.get('title') or project.pid}: "
            + (f"{len(short)} of 6 areas are under what it should have ({', '.join(r['word'] for r in short)})"
               if short else "every measured area is where it should be")
            + (f"; not measured: {', '.join(r['word'] for r in unread)}" if unread else "") + ".")
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "family": fam,
            "family_why": fam_why, "maturity": readiness.maturity(project), "rows": got, "said": said,
            "history": ro.history(factory, project), "home_history": ro.history(factory, None),
            "can_undo": ro.can_undo(factory, project), "can_undo_home": ro.can_undo(factory, None),
            "glossary": readiness.glossary(), "setters": list(ro.SETTERS)}


def across(factory: Any) -> dict[str, Any]:
    from kernel.learn import FACTORY_PID

    out = []
    for p in factory.projects():
        if p.pid == FACTORY_PID:
            continue
        try:
            r = rows(factory, p)
        except Exception as exc:  # noqa: BLE001 - one unreadable project is said, never takes the list down
            out.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "error": type(exc).__name__})
            continue
        out.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "rows": r,
                    "short": sum(1 for x in r if x["state"] in ("look", "gap"))})
    out.sort(key=lambda x: -x.get("short", 0))
    from kernel import readiness_override as ro

    home_levels = ro.levels(factory, None)
    home = {a: v["level"] for a, v in home_levels.items()}
    return {"projects": out, "home": home, "home_levels": home_levels,
            "can_undo_home": ro.can_undo(factory, None), "setters": list(ro.SETTERS),
            "glossary": readiness.glossary()}


def _columns(project: Any) -> list[Column]:
    from kernel.learn import FACTORY_PID

    if project.pid == FACTORY_PID:
        return []
    return [Column(a, AREA_WORD[a], f"{AREA_WORD[a]}: the level now against what it should have", PERSONAS[a])
            for a in AREAS]


def _cells(project: Any) -> dict[str, Cell]:
    out: dict[str, Cell] = {}
    for r in rows(project.factory, project):
        why = f"now {r['now'] or 'not measured'} ({r['now_why']}); should be {r['should']} ({r['why']})"
        label = f"{r['now'] or '?'} / {r['should']}"
        out[r["area"]] = Cell(r["state"], label=label if r["state"] != "na" else "", why=why,
                              evidence_href=href(project.pid, "overview"),
                              fix=FIX.get(r["area"]) if r["state"] in ("look", "gap") else None)
    return out


PROVIDER = Provider(area="readiness", title="Readiness", columns=_columns, cells=_cells,
                    href=lambda pid: href(pid, "overview"), personas=("developer", "product_owner", "it"))
