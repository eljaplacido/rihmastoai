"""Every agent across every project (FR-SWV1-AC-8): one list of lanes, filtered, with what each costs.

``across(factory, window, *, project, tool, band, state)`` reads each live project's swarm (kernel/swarm_plus.py) and
flattens its agent lanes into ``{project, title, key, band, tool, label, state, flags, heartbeat, last_active_at,
cost, reach}``. Archived projects are left out and named; a project whose swarm cannot be read is a row that says why
and never stops the rest. The totals per project and in all are the measured sum of cost with the number of lanes not
measured beside it (never a guessed $0). Lanes are sorted: those that need a person first, then the active ones, then
by cost. Filters: ``project`` (its id), ``tool`` (claude-code, cursor, codex, a band's key for Rihma's agents and the
pipelines), ``band`` and ``state`` (active, waiting, stuck, offline, failed, idle). Reading only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

STATES = ("active", "waiting", "stuck", "offline", "failed", "idle")
SKIP = ("people",)


def _tool(lane: dict[str, Any]) -> str:
    return str(lane.get("harness") or lane.get("band") or "")


def _state_of(lane: dict[str, Any]) -> str:
    flags = lane.get("flags") or []
    return next((f for f in ("waiting", "stuck", "failed", "offline", "active") if f in flags), "idle")


def _row(project: Any, lane: dict[str, Any]) -> dict[str, Any]:
    return {"project": project.pid, "project_title": project.meta.get("title") or project.pid, "key": lane["key"],
            "band": lane.get("band"), "tool": _tool(lane), "label": lane.get("label"), "state": _state_of(lane),
            "lane_state": lane.get("state"), "flags": lane.get("flags") or [], "heartbeat": lane.get("heartbeat"),
            "seen": lane.get("seen"), "last_active_at": lane.get("last_active_at"), "title": lane.get("title"),
            "cost": lane.get("cost"), "reach": lane.get("reach"), "session": lane.get("session"),
            "harness": lane.get("harness")}


def _wanted(r: dict[str, Any], tool: str | None, band: str | None, state: str | None) -> bool:
    if tool and r["tool"] != tool:
        return False
    if band and r["band"] != band:
        return False
    return not state or r["state"] == state or state in r["flags"]


def _totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    measured = [r["cost"] for r in rows if r.get("cost") and r["cost"].get("measured")]
    unmeasured = sum(1 for r in rows if r.get("cost") and not r["cost"].get("measured") and r["band"] != "pipelines")
    return {"lanes": len(rows), "usd": round(sum(float(c.get("usd") or 0) for c in measured), 4),
            "not_measured": unmeasured, "need_you": sum(1 for r in rows if r["state"] in ("waiting", "stuck")),
            "active": sum(1 for r in rows if "active" in r["flags"])}


def _order(r: dict[str, Any]) -> tuple:
    need = r["state"] in ("waiting", "stuck", "failed")
    usd = float((r.get("cost") or {}).get("usd") or 0)
    return (not need, "active" not in r["flags"], -usd, r["project"], str(r["key"]))


def _project_rows(p: Any, window: str, home: Path | None, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """One project's lanes added to ``rows``; its row with its totals, or why it could not be read."""
    from kernel import swarm_plus

    title = p.meta.get("title") or p.pid
    try:
        v = swarm_plus.view(p, window, home=home)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:   # one project's gap never stops the rest
        return {"project": p.pid, "title": title, "error": str(exc)[:200]}
    mine = [_row(p, lane) for lane in v["lanes"] if lane.get("band") not in SKIP]
    rows += mine
    return {"project": p.pid, "title": title, "said": v["said"], "totals": _totals(mine)}


def across(factory: Any, window: str = "24h", *, project: str | None = None, tool: str | None = None,
           band: str | None = None, state: str | None = None, home: Path | None = None) -> dict[str, Any]:
    """Every live project's agent lanes, flattened, filtered and sorted, with totals."""
    from kernel import swarm

    if window not in swarm.WINDOWS:
        raise ValueError(f"the window is one of {', '.join(swarm.WINDOWS)}")
    if state and state not in STATES:
        raise ValueError(f"the state is one of {', '.join(STATES)}")
    rows: list[dict[str, Any]] = []
    projects: list[dict[str, Any]] = []
    skipped = [p.pid for p in factory.projects(archived=True) if p.meta.get("archived")]
    for p in factory.projects():
        if not p.pid.startswith("_") and (not project or p.pid == project):
            projects.append(_project_rows(p, window, home, rows))
    shown = sorted((r for r in rows if _wanted(r, tool, band, state)), key=_order)
    total = _totals(shown)
    return {"window": window, "lanes": shown, "projects": projects, "totals": total, "archived_skipped": skipped,
            "filters": {"project": project, "tool": tool, "band": band, "state": state},
            "tools": sorted({r["tool"] for r in rows if r["tool"]}), "states": list(STATES),
            "said": said(total, projects, skipped)}


def said(total: dict[str, Any], projects: list[dict[str, Any]], skipped: list[str]) -> str:
    live = [p for p in projects if "error" not in p]
    out = (f"{total['lanes']} agent lane(s) on {len(live)} project(s): {total['active']} active, "
           f"{total['need_you']} need you; ${total['usd']:.2f} measured")
    if total["not_measured"]:
        out += f", {total['not_measured']} lane(s) not measured"
    out += "."
    broken = [p for p in projects if "error" in p]
    if broken:
        out += f" {len(broken)} project(s) could not be read: {broken[0]['title']} ({broken[0]['error']})."
    if skipped:
        out += f" Archived, left out: {', '.join(skipped[:5])}."
    return out


__all__ = ["STATES", "across", "said"]
