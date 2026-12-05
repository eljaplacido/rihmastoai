"""Which project needs attention first, and why, by rule from the records (FR-STA1-AC-15, M-239).

``needs_attention(factory, persona, project=None)`` ranks the projects (or, inside one project, what needs it there)
by real problems, in this order of weight:

1. a Health check that fails for real or has values a person must look at, and a run the project refused
   (kernel/next_order.py ``urgent``, its ``failure`` rank);
2. an open incident (its ``incident`` rank);
3. a decision that blocks work until someone decides (its ``blocking`` rank);
4. an area of the scorecard that is failing or needs a look (kernel/scorecard.py; an area not measured is said as
   not measured, and never counts as failing);
5. a live sync alert, critical or a warning (kernel/agent_drift.py ``investigate_sync``, the kept read);
6. a scan that is missing or over a week old (kernel/status_area.py).

Each row gives the project, its title, up to three reasons in plain words, the first next step (label, route and the
cockpit's control) and the fix Rihma applies when one exists (``status.scan`` for a stale scan). Projects with
nothing wrong are counted ("2 look fine"), not listed. Reading only: it never scans and never writes.
"""

from __future__ import annotations

from typing import Any

from kernel.work_structures import plural

WEIGHT = {"failure": 1000, "incident": 200, "blocking": 100, "failing": 40, "look": 8, "critical": 30, "warning": 4,
          "scan": 1}
MAX_REASONS = 3


def _scorecard(factory: Any, persona: str | None, pid: str | None) -> dict[str, list[dict[str, Any]]]:
    """Per project, its scorecard areas that are failing or need a look; an unreadable grid is no reason at all."""
    from kernel import scorecard

    try:
        grid = scorecard.recent(factory, project=pid, persona=persona)
    except (OSError, KeyError, ValueError):
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for r in grid.get("rows") or []:
        if r.get("own"):
            continue
        for c in grid["columns"]:
            cell = r["cells"][c["key"]]
            if cell["state"] in ("failing", "look"):
                out.setdefault(r["project"], []).append({"area": c["key"], "label": c["label"], "state": cell["state"],
                                                         "why": cell.get("why") or "", "href":
                                                         cell.get("evidence_href")})
    return out


def _sync(factory: Any, persona: str | None) -> dict[str, dict[str, Any]]:
    from kernel import agent_drift

    try:
        return agent_drift.investigate_sync(factory, None, fresh=False, persona=persona).get("by_project") or {}
    except (OSError, KeyError, ValueError, TypeError):
        return {}


def _reason(kind: str, said: str, route: str, control: str | None, weight: int, **more: Any) -> dict[str, Any]:
    return {"kind": kind, "said": said, "route": route, "control": control, "weight": weight, **more}


def _steps(project: Any, persona: str | None) -> list[dict[str, Any]]:
    from kernel import next_order

    out = []
    for s in next_order.urgent(project):
        mine = next_order.acts(s, persona)
        out.append(_reason(s["rank"], s["label"] + (f" ({s['why']})" if s.get("why") else ""), s["route"],
                           s.get("control"), WEIGHT[s["rank"]] * (2 if mine else 1), step=s["id"], yours=mine))
    return out


def _project_reasons(project: Any, persona: str | None, areas: list[dict[str, Any]], sync: dict[str, Any] | None,
                     stale: str | None) -> list[dict[str, Any]]:
    pid = project.pid
    out = _steps(project, persona)
    for a in areas:
        out.append(_reason("area", f"{a['label']} {'is failing' if a['state'] == 'failing' else 'needs a look'}"
                           + (f": {a['why']}" if a["why"] else ""), a["href"] or f"#/p/{pid}/overview",
                           "insights_cell", WEIGHT[a["state"]], area=a["area"]))
    if sync and sync.get("worst") in ("critical", "warning"):
        out.append(_reason("sync", f"{plural(int(sync['count']), 'sync alert')}, the worst {sync['worst']}",
                           f"#/p/{pid}/overview", "sync_alerts", WEIGHT[sync["worst"]]))
    if stale:
        out.append(_reason("scan", f"its picture is old: {stale}", f"#/p/{pid}/overview", "project_scan",
                           WEIGHT["scan"], fix="status.scan"))
    return sorted(out, key=lambda r: -r["weight"])


def _stale(project: Any) -> str | None:
    from kernel import status_area

    try:
        return status_area._wants_scan(project)
    except (OSError, KeyError, ValueError):
        return None


def _row(project: Any, reasons: list[dict[str, Any]]) -> dict[str, Any]:
    first = reasons[0]
    fix = next((r["fix"] for r in reasons if r.get("fix")), None)
    return {"project": project.pid, "title": str(project.meta.get("title") or project.pid),
            "score": sum(r["weight"] for r in reasons), "reasons": [r["said"] for r in reasons[:MAX_REASONS]],
            "more": max(0, len(reasons) - MAX_REASONS), "worst": first["kind"],
            "next": {"label": first["said"], "route": first["route"], "control": first["control"]},
            "href": f"#/p/{project.pid}/overview", "fix": fix, "items": reasons}


def needs_attention(factory: Any, persona: str | None, project: Any = None) -> dict[str, Any]:
    """The projects (or the open project's own problems) ranked by real problems, with the first next step each."""
    projects = [project] if project is not None else [p for p in factory.projects()
                                                      if not p.pid.startswith("_") and not p.meta.get("archived")]
    cards = _scorecard(factory, persona, project.pid if project is not None else None)
    sync = _sync(factory, persona)
    rows, fine = [], 0
    for p in projects:
        reasons = _project_reasons(p, persona, cards.get(p.pid, []), sync.get(p.pid), _stale(p))
        if reasons:
            rows.append(_row(p, reasons))
        else:
            fine += 1
    rows.sort(key=lambda r: (-r["score"], r["title"].lower()))
    stale = [r["project"] for r in rows if r["fix"] == "status.scan"]
    return {"persona": persona, "project": project.pid if project is not None else None, "rows": rows, "fine": fine,
            "stale": stale, "line": line(rows, fine, project), "measured_at": factory.clock.stamp()}


def line(rows: list[dict[str, Any]], fine: int, project: Any = None) -> str:
    """The ranking in one line: '2 projects need attention, Shop first; 3 look fine'."""
    if project is not None:
        if not rows:
            return f"Nothing needs attention in {project.meta.get('title') or project.pid}."
        n = len(rows[0]["items"])
        return f"{plural(n, 'thing')} need attention in {rows[0]['title']}; first: {rows[0]['next']['label']}."
    if not rows:
        return f"No project needs attention now; {plural(fine, 'project')} look fine." if fine else "No project yet."
    tail = f"; {plural(fine, 'project')} look fine" if fine else ""
    return f"{plural(len(rows), 'project')} need attention, {rows[0]['title']} first{tail}."


__all__ = ["WEIGHT", "line", "needs_attention"]
