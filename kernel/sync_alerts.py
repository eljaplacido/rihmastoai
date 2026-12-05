"""Sync alerts per project (FR-SAL1, FB-0004): the live alerts of kernel/agent_drift.py grouped per project, worst
first, filtered by kind, as the top bar's bell (cockpit/static/alerts_bell.js) and Ask Rihma both show them.

- ``by_project(alerts)``: each project with alerts, its title, how many and its worst severity, counted over every
  alert before the list is cut to its first 30, so a project with only warnings never drops out of the bell's
  project filter;
- ``grouped(factory, project=None, category=None)``: the kept investigation (FR-PRF1: read again at most once a
  minute while the records stand), filtered by kind, grouped per project worst first, then by count, then by
  title, the same order as the bell.

Read only. Each alert keeps the route and the control that act on it, and the step its own ask names.
"""

from __future__ import annotations

from typing import Any

from kernel.sync_alerts_more import CATEGORY_WORDS as _MORE_WORDS

SEV_RANK = {"critical": 0, "warning": 1, "info": 2}
# Each kind of alert in words, and the control of the cockpit's map that acts on it.
CATEGORIES = {
    "deploy": ("Deploy sync: an environment is failing", "destinations_check"),
    "deploy_drift": ("Deploy behind code: an environment runs an older release", "destinations_map"),
    "ci_cd": ("CI/CD and checks", "health_run"),
    "ide_sync": ("Local edits not synced", "wip_card"),
    "hitl": ("People in the loop", "hitl_waiting"),
    "judgement": ("Missing viewpoints", "decide"),
    "github": ("GitHub connection and CI access", "connect_test"),
    "database": ("Database connection and checks", "connect_test"),
}
CATEGORY_WORDS = {
    "deploy": ("deploy", "deployment", "production", "staging", "environment", "failing where"),
    "deploy_drift": ("behind", "drift", "older release", "behind code"),
    "ci_cd": ("ci", "ci/cd", "check", "checks", "pipeline", "health"),
    "ide_sync": ("local", "uncommitted", "ide", "wip", "edits"),
    "hitl": ("people", "loop", "ask", "asks", "hitl"),
    "judgement": ("lens", "lenses", "viewpoint", "viewpoints", "judgement"),
    **_MORE_WORDS,
}


def _rank(severity: Any) -> int:
    return SEV_RANK.get(str(severity), 3)


def by_project(alerts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each project with alerts: its title, how many and its worst severity, over every alert given."""
    out: dict[str, dict[str, Any]] = {}
    for a in alerts:
        pid = str(a.get("project") or "")
        row = out.setdefault(pid, {"title": a.get("project_title") or pid, "count": 0, "worst": "info"})
        row["count"] += 1
        if _rank(a.get("severity")) < _rank(row["worst"]):
            row["worst"] = a.get("severity")
    return out


def category_of(words: str) -> str | None:
    """The kind of alert the words name ("show only CI alerts"), or None."""
    low = f" {str(words or '').lower()} "
    for cat, said in sorted(CATEGORY_WORDS.items(), key=lambda kv: kv[0] != "deploy_drift"):
        if any(f" {w} " in low or f" {w}," in low for w in said):
            return cat
    return None


def _groups(alerts: list[dict[str, Any]], counted: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One group per project, worst first, then by count, then by title: its alerts in the list, and its count and
    worst over every alert (``counted``, the investigation's by_project, made before the list is cut to its first
    30), so a project past the cut keeps its own count, or is a group with no alert listed."""
    rows: dict[str, list[dict[str, Any]]] = {}
    for a in alerts:
        rows.setdefault(a["project"], []).append(a)
    out = []
    for pid in dict.fromkeys([*rows, *counted]):
        listed, total = rows.get(pid, []), counted.get(pid) or {}
        title = str((listed[0].get("project_title") if listed else None) or total.get("title") or pid)
        worst = total.get("worst") or (listed[0].get("severity") if listed else "info")
        out.append({"project": pid, "title": title, "worst": worst, "count": int(total.get("count") or len(listed)),
                    "alerts": listed})
    return sorted(out, key=lambda g: (_rank(g["worst"]), -g["count"], g["title"].lower()))


def grouped(factory: Any, project: Any | None = None, category: str | None = None, *,
            persona: str | None = None, fresh: bool = False) -> dict[str, Any]:
    """The live alerts grouped per project, worst first; ``category`` keeps one kind. With every kind, each group's
    count and worst are over all its alerts, past the list's first 30 too."""
    from kernel import agent_drift

    data = agent_drift.investigate_sync(factory, project, fresh=fresh, persona=persona)
    alerts = [a for a in data.get("alerts") or [] if category is None or a.get("category") == category]
    alerts.sort(key=lambda a: (_rank(a.get("severity")), not a.get("blocking")))
    cats: dict[str, int] = {}
    for a in data.get("alerts") or []:
        cats[a["category"]] = cats.get(a["category"], 0) + 1
    counted = (data.get("by_project") or {}) if category is None else {}
    if project is not None:
        counted = {pid: row for pid, row in counted.items() if pid == project.pid}
    projects = _groups(alerts, counted)
    return {"headline": data.get("headline"), "at": data.get("at"), "scope": data.get("scope"),
            "checked_projects": data.get("checked_projects"), "solo": data.get("solo"), "category": category,
            "projects": projects, "categories": cats, "by_project": data.get("by_project") or {},
            "critical_count": data.get("critical_count", 0), "warning_count": data.get("warning_count", 0)}


def control_of(alert: dict[str, Any]) -> str:
    """The control of the map that acts on an alert."""
    return str(alert.get("control") or CATEGORIES.get(str(alert.get("category")), ("", "sync_alerts"))[1])


__all__ = ["CATEGORIES", "SEV_RANK", "by_project", "category_of", "control_of", "grouped"]
