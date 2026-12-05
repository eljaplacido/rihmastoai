"""Deploy sync alerts (FR-SYN1): what runs where, read as alerts beside the IDE, CI and people-in-the-loop ones.

kernel/agent_drift.py investigates dev-to-deploy sync; this module gives it the deploy half, read from the
project's destinations (kernel/destinations.py ``view``: each environment of the delivery plan on its paved road,
and any deployment Rihmasto follows), never probed again here:

- an environment that is **failing** (its last probe or check failed, an incident is open there, or a newer release
  failed there) is a critical alert, ``deploy``, that blocks work: it names the environment, its road and why;
- an environment that runs an **older release** than the project's latest one is a warning, ``deploy_drift``: what
  runs there is behind the code line;
- an environment whose health was **not measured**, one only planned or configured, and a project with no roads
  give no alert: not measured is never a failure, and nothing to deploy is nothing out of sync.

Read only: nothing here writes a file or a record.
"""

from __future__ import annotations

from typing import Any

LIVE = ("healthy", "delivered")
PERSONAS_FAILING = ["operations", "it", "developer"]
PERSONAS_DRIFT = ["operations", "developer"]


def _rows(project: Any) -> list[dict[str, Any]]:
    """The project's deployed destinations, or none when they cannot be read (said nowhere as a failure)."""
    from kernel import destinations

    try:
        return list((destinations.view(project).get("groups") or {}).get("deployed") or [])
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        return []


def _latest(project: Any) -> dict[str, Any]:
    from kernel.deliver import latest_release

    try:
        return latest_release(project) or {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _env_words(row: dict[str, Any]) -> str:
    env = str(row.get("environment") or "an environment").capitalize()
    road = (row.get("details") or {}).get("road")
    return f"{env} on {road}" if road else env


def _base(project: Any, row: dict[str, Any]) -> dict[str, Any]:
    pid = project.pid
    return {"project": pid, "project_title": str(project.meta.get("title") or pid),
            "environment": row.get("environment"), "route": f"#/p/{pid}/destinations",
            "control": "destinations_check"}


def failing(project: Any, row: dict[str, Any]) -> dict[str, Any]:
    """A failing environment: a critical alert that blocks work."""
    out = _base(project, row)
    title = out["project_title"]
    why = str(row.get("note") or (row.get("health") or {}).get("why") or "its last probe or check failed")
    where = _env_words(row)
    return out | {"severity": "critical", "category": "deploy", "blocking": True, "personas": list(PERSONAS_FAILING),
                  "title": f"{where} is failing in {title}", "detail": why[:200],
                  "ask_prompt": (f"[UI focus · Sync alert] {where} is failing in {title}: {why[:160]}. "
                                 "Explain what failed there and what to do first.")}


def _behind(row: dict[str, Any], latest: dict[str, Any]) -> bool:
    last = row.get("last_delivery") or {}
    try:
        newer = int(latest.get("release") or 0) > int(last.get("release") or 0)
    except (TypeError, ValueError):
        return False
    same = last.get("revision") and last.get("revision") == latest.get("rev12")
    return bool(last) and newer and not same and latest.get("state") != "failed"


def drift(project: Any, row: dict[str, Any], latest: dict[str, Any]) -> dict[str, Any]:
    """An environment that runs an older release than the latest: a warning, behind the code line."""
    out = _base(project, row)
    last = row.get("last_delivery") or {}
    title, where = out["project_title"], _env_words(row)
    runs = f"release {last.get('release')} ({last.get('revision') or 'revision not said'})"
    newest = f"release {latest.get('release')} ({latest.get('rev12') or 'revision not said'})"
    return out | {"severity": "warning", "category": "deploy_drift", "blocking": False,
                  "personas": list(PERSONAS_DRIFT), "title": f"{where} runs {runs}, behind {newest} in {title}",
                  "detail": f"The latest release is {newest}; {where} still runs {runs}.",
                  "ask_prompt": (f"[UI focus · Sync alert] {where} in {title} runs {runs}, behind {newest}. "
                                 "Should it be delivered or promoted, and what holds it?")}


def project_alerts(project: Any) -> list[dict[str, Any]]:
    """The deploy alerts of one project: failing environments (critical), then those behind the latest release."""
    rows = _rows(project)
    if not rows:
        return []
    latest = _latest(project)
    out = [failing(project, r) for r in rows if r.get("state") == "failing"]
    out += [drift(project, r, latest) for r in rows if r.get("state") in LIVE and _behind(r, latest)]
    return out


__all__ = ["drift", "failing", "project_alerts"]
