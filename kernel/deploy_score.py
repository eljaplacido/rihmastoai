"""The scorecard's "Where it runs, followed" column (FR-DPL2): each project's followed deployments, in one cell.

- **ok**: every followed deployment healthy ("3 followed, healthy");
- **failing**: one is failing;
- **look**: one is further behind the code line than allowed, or a deploy has been in progress for over an hour;
- **not measured**: one could not be read, with why (never "down");
- **suggested**: none followed, and discovery found where it runs (fix: Follow where it already runs);
- **gap**: none followed and nothing found: say where it runs.

Reading only: the cell reads the checks' last results and the cached discovery, never gh.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import deploy_discover  # noqa: F401  (registers its fixes: Follow where it already runs)
from kernel.scorecard import Cell, Column, Provider

COLUMN = Column("deployments", "Where it runs, followed", "the places it already runs are followed: up, current, "
                "and their last deploy read", ("it", "operations", "developer"))
FIX = "deployments.follow.found"


def columns(project: Any) -> list[Column]:
    return [] if project.pid.startswith("_") else [COLUMN]


def _long_deploy(row: dict[str, Any], now: dt.datetime) -> bool:
    details = row.get("details") or {}
    if details.get("deploy") != "in_progress":
        return False
    at = (details.get("deployed") or {}).get("at")
    try:
        started = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return False
    return (now - started).total_seconds() > 3600


def _nothing_followed(project: Any, href: str) -> Cell:
    found = deploy_discover.cached(project)
    if found:
        return Cell("suggested", count=len(found), label=f"{len(found)} found",
                    why="it runs somewhere not followed: " + found[0]["why"], evidence_href=href, fix=FIX)
    return Cell("gap", why="no followed deployment: say where it runs, if it already runs somewhere",
                evidence_href=href)


def _why(row: dict[str, Any]) -> str:
    return str((row.get("health") or {}).get("why") or row["label"])


def _to_look_at(rows: list[dict[str, Any]], now: Any) -> list[dict[str, Any]]:
    """Behind more than allowed, or a deploy in progress for over an hour."""
    return [r for r in rows if (r.get("details") or {}).get("cause") == "deploy_behind" or _long_deploy(r, now)]


def _cell(project: Any) -> Cell:
    from kernel import deploy_view

    href = f"#/p/{project.pid}/destinations"
    rows = deploy_view._rows(project)
    if not rows:
        return _nothing_followed(project, href)
    failing = [r for r in rows if r["state"] == "failing"]
    if failing:
        return Cell("failing", count=len(failing), label=f"{len(failing)} failing",
                    why=_why(failing[0]), evidence_href=href)
    look = _to_look_at(rows, project.factory.clock.now())
    if look:
        return Cell("look", count=len(look), label=f"{len(look)} to look at",
                    why=_why(look[0]), evidence_href=href)
    unread = [r for r in rows if r["state"] in ("not measured", "configured")]
    if unread:
        why = (unread[0].get("health") or {}).get("why") or "configured: read at its next check"
        return Cell("not_measured", label=f"{len(unread)} not read", why=str(why), evidence_href=href)
    return Cell("ok", count=len(rows), label=f"{len(rows)} followed, healthy",
                why=f"{len(rows)} followed deployment{'s' if len(rows) != 1 else ''}, healthy", evidence_href=href)


def cells(project: Any) -> dict[str, Cell]:
    return {"deployments": _cell(project)}


PROVIDER = Provider(area="deployments", title="Where it runs, followed", columns=columns, cells=cells,
                    href=lambda pid: f"#/p/{pid}/destinations", personas=("it", "operations", "developer"))
