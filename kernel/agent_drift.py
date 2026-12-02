"""Agent performance, context drift, tool/skill telemetry, and proactive Dev-to-Deploy Sync investigations.

Gives developers, IT, and business owners honest visibility between IDE coding agents and live deployment:
- ``report(project)`` compares local IDE/terminal agents vs Rihmasto builder cells, evaluates context drift
  against mapped project areas, aggregates tool/skill usage, and measures rework/gate-failure loops.
- ``investigate_sync(factory, project)`` actively investigates IDE/WIP sync, CI/CD & health checks, deploy
  readiness, overdue HITL asks, and missing judgement lenses, returning prioritized clarity alerts.
"""

from __future__ import annotations

import functools
from collections import Counter
from typing import Any

from kernel import agent_channel as ch
from kernel import hitl, ide, judgement, kept_answers, mycelium, path_guard, wip
from kernel.learn import FACTORY_PID
from kernel.projections import cell as cell_proj


def _safe_wip(project: Any) -> dict[str, Any]:
    try:
        return wip.read(project)
    except (OSError, ValueError, RuntimeError):
        return {"measured": False}


def _safe_local(project: Any) -> dict[str, Any]:
    from kernel import agent_sessions

    return agent_sessions.project_view(project)      # the source the Swarm reads


def _repo_ai_lists(project: Any) -> tuple[list[str], list[str]]:
    try:
        ctx = ide.context(project)
    except (OSError, ValueError, RuntimeError):
        return [], []
    skills = [str(x.get("name") or x.get("path") or "") for x in (ctx.get("skills") or []) if isinstance(x, dict)]
    mcp_servers = [str(s.get("name") or "") for m in (ctx.get("mcp") or [])
                   for s in (m.get("servers") or []) if isinstance(s, dict)]
    return skills[:12], mcp_servers[:12]


def _tool_summary(sessions: list[dict[str, Any]], project: Any) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    for s in sessions:
        for name, n in (s.get("tools") or {}).items():
            counts[str(name)] += int(n or 0)
    skills, mcp_servers = _repo_ai_lists(project)
    return {"top_tools": [{"tool": k, "count": v} for k, v in counts.most_common(8)],
            "total_tool_calls": sum(counts.values()),
            "configured_skills": skills, "configured_mcp": mcp_servers}


def _collect_touched(sessions: list[dict[str, Any]], w: dict[str, Any]) -> list[str]:
    seen: dict[str, None] = {}
    for s in sessions:
        for fp in (s.get("files_touched") or []):
            if fp:
                seen[str(fp)] = None
    for a in (w.get("areas") or []):
        for fp in (a.get("files") or []):
            if fp:
                seen[str(fp)] = None
    return list(seen)


def _known_areas(project: Any) -> list[str]:
    areas = [a for a in (project.meta.get("areas") or []) if isinstance(a, dict)]
    return [k for k in (str(a.get("path") or a.get("name") or "").strip("/").lower() for a in areas) if k]


def _drift_eval(project: Any, sessions: list[dict[str, Any]], w: dict[str, Any]) -> dict[str, Any]:
    touched = _collect_touched(sessions, w)
    if not touched:
        return {"state": "not_measured", "touched_count": 0, "off_scope_files": [],
                "line": "No recent local file edits traced yet to evaluate context drift."}
    known = _known_areas(project)
    if not known:
        return {"state": "aligned", "touched_count": len(touched), "off_scope_files": [],
                "line": f"{len(touched)} file(s) touched; define project areas to tighten drift checks."}
    off = [fp for fp in touched if not any(fp.lower().startswith(a) for a in known)]
    ratio = len(off) / max(1, len(touched))
    state = "drifting" if ratio >= 0.5 and len(off) >= 3 else ("watch" if off else "aligned")
    line = (f"{len(off)} of {len(touched)} touched file(s) sit outside mapped project areas — check for scope drift."
            if off else f"All {len(touched)} touched file(s) align with mapped project areas.")
    return {"state": state, "touched_count": len(touched), "off_scope_files": off[:8], "line": line}


def _rework_eval(project: Any) -> dict[str, Any]:
    try:
        runs = cell_proj(project)
    except (OSError, ValueError, RuntimeError):
        runs = []
    if not runs:
        return {"measured": False, "runs": 0, "passed": 0, "failed": 0, "rework_ratio": None,
                "line": "No Rihmasto builder cell runs recorded yet (work is currently IDE-driven)."}
    passed = sum(1 for r in runs if r.get("verdict") == "passed")
    failed = sum(1 for r in runs if r.get("verdict") == "failed")
    ratio = round(len(runs) / max(1, passed), 2) if passed else None
    return {"measured": True, "runs": len(runs), "passed": passed, "failed": failed, "rework_ratio": ratio,
            "line": f"{passed} passed / {failed} failed across {len(runs)} cell run(s)."}


def report(project: Any) -> dict[str, Any]:
    """Agent performance, context drift, tool/skill usage, and IDE-vs-Rihmasto throughput."""
    w = _safe_wip(project)
    la = _safe_local(project)
    sessions = la.get("sessions") or []
    active_ide = sum(1 for s in sessions if s.get("active"))
    msgs = ch.read(project).get("messages") or []
    drift = _drift_eval(project, sessions, w)
    touched = _collect_touched(sessions, w)
    guard = path_guard.check(project, touched)
    tools = _tool_summary(sessions, project)
    rework = _rework_eval(project)
    return {
        "project": project.pid,
        "title": project.meta.get("title") or project.pid,
        "ide_vs_rihmasto": {"ide_sessions": len(sessions), "ide_active": active_ide,
                            "rihmasto_runs": rework["runs"], "channel_posts": len(msgs),
                            "uncommitted_files": int((w.get("work") or {}).get("total") or 0)},
        "context_drift": drift,
        "path_guard": guard,
        "tool_usage": tools,
        "rework": rework,
        "cannot_see": list(la.get("cannot_see") or []),
    }


def _dev_ci_alerts(project: Any, pid: str, title: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    w = _safe_wip(project)
    dirty = int((w.get("work") or {}).get("total") or 0)
    if dirty >= 5:
        out.append({"severity": "warning", "project": pid, "project_title": title, "category": "ide_sync",
                    "title": f"{dirty} uncommitted local file(s) in {title}",
                    "detail": f"Branch {w.get('branch') or 'working copy'} has local edits not yet synced.",
                    "route": f"#/p/{pid}/map",
                    "ask_prompt": (f"[UI focus · Sync alert] {title} has {dirty} uncommitted local files. "
                                   "Summarize what changed and whether it is ready to commit or hand off.")})
    pipes = mycelium.ci_pipelines(project)
    try:
        from kernel.checks import store as cstore

        enabled_keys = list(cstore.enabled(project))
        failing = [k for k in enabled_keys
                   if ((cstore.results(project, k, limit=1) or [{}])[-1]).get("verdict") == "failed"]
    except (OSError, ValueError, RuntimeError):
        enabled_keys, failing = [], []
    if failing:
        joined = ", ".join(failing[:4])
        out.append({"severity": "critical", "project": pid, "project_title": title, "category": "ci_cd",
                    "title": f"{len(failing)} failing health check(s) in {title}",
                    "detail": "Failing: " + joined, "route": f"#/p/{pid}/health",
                    "ask_prompt": (f"[UI focus · Sync alert] Health checks {joined} failed in {title}. "
                                   "Explain the root cause and how to fix them.")})
    elif pipes["count"] and not enabled_keys:
        prov = ", ".join(p["provider"] for p in pipes["detected"][:3])
        out.append({"severity": "info", "project": pid, "project_title": title, "category": "ci_cd",
                    "title": f"CI/CD found in {title}, but no Health checks enabled",
                    "detail": f"Detected {prov}.", "route": f"#/p/{pid}/health",
                    "ask_prompt": (f"[UI focus · Sync alert] {title} has CI/CD ({prov}) but no Health checks yet. "
                                   "Which checks should I enable first?")})
    return out


def _hitl_lens_alerts(project: Any, pid: str, title: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        open_asks = [a for a in hitl.asks(project) if a.get("state") == "open"]
    except (OSError, ValueError, RuntimeError):
        open_asks = []
    if open_asks:
        out.append({"severity": "warning", "project": pid, "project_title": title, "category": "hitl",
                    "title": f"{len(open_asks)} open human-in-the-loop ask(s) in {title}",
                    "detail": str(open_asks[0].get("text") or "")[:120], "route": f"#/p/{pid}/loop",
                    "ask_prompt": (f"[UI focus · Sync alert] Summarize the open People-in-the-loop asks in {title} "
                                   "and suggest who should answer next.")})
    jg = judgement.summary(project.factory, project)
    missing = [it for it in jg.get("open_lenses") or [] if it.get("missing")]
    if missing:
        names = ", ".join(sorted({m["label"] for it in missing for m in it["missing"]})[:3])
        out.append({"severity": "warning", "project": pid, "project_title": title, "category": "judgement",
                    "title": f"Missing judgement lens(es) in {title}: {names}",
                    "detail": f"{len(missing)} open decision(s) touch viewpoints that have not weighed in yet.",
                    "route": f"#/p/{pid}/inbox",
                    "ask_prompt": (f"[UI focus · Missing lenses] {title} has open decisions missing viewpoints "
                                   f"({names}). Explain what those lenses should check before we approve.")})
    return out


def _project_alerts(project: Any) -> list[dict[str, Any]]:
    pid = project.pid
    title = str(project.meta.get("title") or pid)
    return _dev_ci_alerts(project, pid, title) + _hitl_lens_alerts(project, pid, title)


_ALERTS = kept_answers.Kept("sync alerts", fresh_s=60.0, size=256)


def _alerts(factory: Any, targets: list[Any], fresh: bool) -> tuple[list[dict[str, Any]], list[str]]:
    """Every target's alerts (kept per project, or read now when ``fresh``) and when each project's were read."""
    alerts: list[dict[str, Any]] = []
    home = kept_answers.home_mark(factory)
    times = []
    for p in targets:
        try:
            got = _ALERTS.get((str(factory.home), p.pid), kept_answers.project_mark(p, home),
                              functools.partial(_project_alerts, p), fresh=fresh, stale_ok=True)
        except (OSError, ValueError, RuntimeError, KeyError):
            continue
        alerts.extend(dict(a) for a in got.value)
        times.append(got.measured_at)
    return alerts, times


def investigate_sync(factory: Any, project: Any | None = None, *, fresh: bool = True) -> dict[str, Any]:
    """Proactively investigate IDE-to-deploy sync, CI/CD health, HITL stalls, and missing lenses. A page's read
    (``fresh`` False) reuses each project's alerts for a minute while its records and commits stand, and past that
    serves them while it reads them again in the background (FR-PRF1); ``at`` is when the oldest was read."""
    targets = [project] if project is not None else [p for p in factory.projects() if p.pid != FACTORY_PID]
    alerts, times = _alerts(factory, targets, fresh)
    order = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: (order.get(a["severity"], 9), a["project"]))
    crit = sum(1 for a in alerts if a["severity"] == "critical")
    warn = sum(1 for a in alerts if a["severity"] == "warning")
    headline = (f"{crit} critical and {warn} attention alert(s) across {len(targets)} project(s)."
                if (crit or warn) else f"All {len(targets)} project(s) look synced and calm right now.")
    at = min(times) if times and not fresh else factory.clock.stamp()
    return {"at": at, "scope": project.pid if project else "all",
            "checked_projects": len(targets), "alert_count": len(alerts),
            "critical_count": crit, "warning_count": warn, "alerts": alerts[:30], "headline": headline}


__all__ = ["investigate_sync", "report"]
