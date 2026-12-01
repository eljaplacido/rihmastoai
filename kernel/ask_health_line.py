"""The one health line Ask Rihma says (FR-ASK1): the project's build track, its Health checks and its open incidents
read together, so "status?" never says "on track" beside a failing check, an open incident or no check at all.

- the build track (kernel/status.py ``health``) off track: that state with its first reasons, and the checks failing
  and incidents open beside it;
- on track, but a check failing or an incident open (the Health view, kernel/checks/health.py, and kernel/
  incidents.py): at risk, naming them;
- on track with no check enabled: not measured, as Health and "is it healthy?" say it;
- else on track.
"""

from __future__ import annotations

from typing import Any


def _beside(project: Any) -> tuple[list[str], bool]:
    """What Health and Incidents hold against it ("1 check failing: Test suite", "incident I-0039 open"), and
    whether any check is enabled."""
    from kernel import incidents as inc
    from kernel.checks.health import LOOK, project_health, standing

    out: list[str] = []
    try:
        h = project_health(project)
    except (OSError, ValueError, KeyError):
        h = {"failing": [], "checks": [1], "line": ""}
    if h.get("failing") or any(standing(r) == LOOK for r in h.get("checks") or [] if isinstance(r, dict)):
        out.append(str(h.get("line") or ""))      # a check to look at is said too, as the Health tab says it
    try:
        open_ = [i["id"] for i in inc.incidents(project.factory, pid=project.pid) if i["state"] not in inc.DONE]
    except (OSError, ValueError, KeyError):
        open_ = []
    if open_:
        out.append(f"{len(open_)} incident(s) open: {', '.join(open_[:3])}")
    return out, bool(h.get("checks", [1]))


def said(project: Any) -> str:
    """"Health: at risk (...)." for the project, read as Health and Incidents read it."""
    from kernel.status import health

    h = health(project)
    against, measured = _beside(project)
    extra = f", and {'; '.join(against)} (see Health)" if against else ""
    if h["status"] != "on_track":
        why = "; ".join(str(r) for r in (h.get("reasons") or [])[:2])
        return f"Health: {h['status'].replace('_', ' ')}{f' ({why})' if why else ''}{extra}."
    if against:
        return f"Health: at risk: {'; '.join(against)} (see Health)."
    if not measured:
        return "Health: not measured: no check is enabled (the Health tab turns the suggested ones on)."
    return "Health: on track."
