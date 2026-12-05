"""Health (FR-CHK1): each enabled check's last result, its trend and when it last ran, per project and across
the factory; and what feeds What's next ("2 checks failing: Dependency audit, CI/CD status") and Home. Each row
carries its cause (FR-HLT1, kernel/health_causes.py), and the factory's view its cause board and a headline split
by realness ("1 real failure · 2 values need a look · 20 setup gaps (18 Rihma can fix)").

Read only: nothing here runs a check or writes a file. A check that never ran is "not run yet", and a
not measured result is shown as not measured with why, never as passed.

Each row's ``standing`` is what Health counts and says, from its cause (the one source Automations, Insights, Home
and Ask read too): failed only for a real failure, needs a look for values a person decides, not measured for a setup
gap (tests that could not start, hits not weighed yet) even when the run's own verdict was failed.
"""

from __future__ import annotations

from typing import Any

from kernel.checks import catalogue, public
from kernel.checks import store as cstore
from kernel.store import Factory, Project

TREND = 10


def _row(project: Project, key: str, entry: dict[str, Any]) -> dict[str, Any]:
    check = catalogue().get(entry.get("kind") or key.split(":")[0])
    rows = cstore.results(project, key, TREND)
    last = rows[-1] if rows else None
    name = key.split(":", 1)[1] if ":" in key else None
    return {"check": key, "kind": entry.get("kind"), "label": (check.label if check else key) + (f" ({name})" if name
                                                                                                 else ""),
            "what": check.what if check else "", "config": entry.get("config") or {}, "every": entry.get("every"),
            "on_fail": entry.get("on_fail") or [], "enabled_by": {k: entry.get("by", {}).get(k)
                                                                   for k in ("person", "persona", "at")},
            "runs_code": bool(check and check.runs_code), "running": cstore.running(project, key),
            "last": last, "state": last["verdict"] if last else "not run yet",
            "trend": [{"verdict": r["verdict"], "at": r["at"]} for r in rows]}


LOOK = "needs a look"
_STANDING = {"ok": "passed", "failing": "failed", "look": LOOK}


def standing(r: dict[str, Any]) -> str:
    """What a row counts as: its cause-aware state when it has one (``now``), else its last verdict."""
    if "now" not in r:
        return str(r["state"])
    return _STANDING.get(r["now"]) or ("not run yet" if r["state"] == "not run yet" else "not measured")


def counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    out = {"passed": 0, "failed": 0, LOOK: 0, "not measured": 0, "not run yet": 0}
    for r in rows:
        key = standing(r)
        out[key] = out.get(key, 0) + 1
    return out


def _caused(project: Project, row: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """A check's row with its cause (what it means, whether it is real, its fix: kernel/health_causes.py) and what
    it stands at from that cause."""
    from kernel import health_causes

    got = health_causes.check_row(project, row["check"], entry)
    out = row | {"cause": got["cause"], "now": got["state"], "judged": got["judged"]}
    return out | {"standing": standing(out)}


def _health_impact(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What the checks' recent runs and standing mean (kernel/chart_impact.py): not measured is never failing."""
    from kernel.chart_impact import NOT_ENOUGH

    c = counts(rows)
    measured = c["passed"] + c["failed"] + c[LOOK]
    nm = c["not measured"] + c["not run yet"]
    if not measured:
        return {"said": f"Nothing measured ({nm} not measured or not run yet): {NOT_ENOUGH}.", "tone": "nm",
                "fix": None}
    tail = f" ({nm} not measured)" if nm else ""
    if c["failed"]:
        return {"said": f"{c['failed']} of {measured} measured checks failing{tail}. Look at the real failures first.",
                "tone": "warning", "fix": None}
    if c[LOOK]:
        return {"said": f"{c[LOOK]} of {measured} measured checks need a look, none failing{tail}.",
                "tone": "warning", "fix": None}
    return {"said": f"All {measured} measured checks passing{tail}.", "tone": "good", "fix": None}


def project_health(project: Project) -> dict[str, Any]:
    from kernel.checks.recommend import for_project

    on = cstore.enabled(project)
    rows = [_caused(project, _row(project, key, entry), entry) for key, entry in sorted(on.items())]
    failing = [r["label"] for r in rows if standing(r) == "failed"]
    return {"project": project.pid, "title": project.meta.get("title"), "checks": rows, "counts": counts(rows),
            "failing": failing, "line": line(rows), "impact": _health_impact(rows), "catalogue": public(),
            "recommended": for_project(project, on)}


def _said(n: int, what: str, labels: list[str]) -> str:
    return f"{n} check{'s' if n != 1 else ''} {what}: {', '.join(labels)}"


def line(rows: list[dict[str, Any]]) -> str:
    """One sentence for What's next and Home: real failures first, then values to look at, then what could not be
    measured (a setup gap is said as not measured, never as failing)."""
    by: dict[str, list[str]] = {}
    for r in rows:
        by.setdefault(standing(r), []).append(r["label"])
    said = [_said(len(by[k]), w, by[k]) for k, w in (("failed", "failing"), (LOOK, "to look at"),
                                                       ("not measured", "not measured")) if by.get(k)]
    if said:
        return said[0]
    if rows and len(by.get("passed") or []) == len(rows):
        return f"all {len(rows)} checks passing"
    return "no check has run yet" if rows else "no check enabled"


def factory_health(factory: Factory) -> dict[str, Any]:
    projects = []
    for project in factory.projects():
        if project.pid.startswith("_"):
            continue
        h = project_health(project)
        projects.append({k: h[k] for k in ("project", "title", "checks", "counts", "failing", "line")})
    rows = [r for p in projects for r in p["checks"]]
    failing = [f"{p['project']}: {label}" for p in projects for label in p["failing"]]
    from kernel import health_causes

    causes = health_causes.board(factory)
    head = health_causes.headline(causes)
    return {"projects": projects, "counts": counts(rows), "failing": failing, "catalogue": public(),
            "causes": causes, "headline": head, "line": head["line"] if rows else line(rows),
            "impact": _health_impact(rows)}


def next_action(project: Project) -> dict[str, Any] | None:
    """The What's next action when checks fail on the project: open Health and run them again."""
    rows = project_health(project)["checks"]
    failing = [r for r in rows if standing(r) == "failed"]
    if not failing:
        return None
    return {"id": "checks_failing", "label": line(rows), "personas": list(cstore.ENABLERS), "control": "health_run",
            "view": "checks", "command": f"rihmasto checks run {project.pid} {failing[0]['check']} --person ... "
                                         "--persona ..."}


def with_failing(project: Project, nxt: dict[str, Any]) -> dict[str, Any]:
    """What's next (kernel/next_step.py) with the failing checks said, when there are any."""
    try:
        act = next_action(project)
    except (OSError, ValueError):
        return nxt
    return dict(nxt, actions=list(nxt.get("actions") or []) + [act]) if act else nxt
