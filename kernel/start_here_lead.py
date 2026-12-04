"""One next step on a project's first screen (FR-LND2).

Start here sits at the top of the Board. Under it, the developer briefing's "Next development step" used to say
"Every task is merged: release it or take the next change" on a project just adopted, while Start here asked to read
its repository and assess it: two answers to the same question on one screen. When the board itself has nothing to
build (``idle``: no task to start, follow, fix or decide), the briefing's step is Start here's first step, the same
place and control, and says so. A step the board has for a task stays the board's.
"""

from __future__ import annotations

from typing import Any

SETS_UP = (None, "*", "developer", "it")     # who acts on Health's setup fix, as the persona guide says it


def lead(project: Any, step: dict[str, Any], persona: str | None = None, *, idle: bool = True) -> dict[str, Any]:
    """The briefing's next step: the board's own, or Start here's first when the board is idle (and ``idle`` lets it);
    a real failure, an open incident or a blocking decision ``persona`` acts on comes first (FR-NXT1), then a fix
    Health has ready that keeps the project's checks from measuring it (FR-SWO1)."""
    if project.pid.startswith("_"):
        return step
    if not (idle and step.get("idle")):
        return _urgent_first(project, step, persona) or _health_first(project, step, persona)
    from kernel import start_here

    try:
        picked, _ = start_here.steps(project, persona)
    except (OSError, ValueError, KeyError):
        return step
    if not picked:
        return step
    s = picked[0]
    return {"title": s["label"], "why": f"{s['why']} (the first step of Start here above)", "task": None,
            "action": _action(s), "from": "start_here", "board": step["title"]}


def _action(s: dict[str, Any]) -> dict[str, Any]:
    """Do this now, as Start here's own button does it: a fix Health has ready carries the fix, so its confirmation
    opens in place instead of a long scroll to a list where it may be hidden (sweep SW-board-4)."""
    return {"label": "Do this now", "route": s["route"], "control": s.get("control")} | (
        {"fix": s["fix"]} if s.get("fix") else {})


def _urgent_first(project: Any, step: dict[str, Any], persona: str | None) -> dict[str, Any] | None:
    """The first step of the one order (kernel/next_order.py) the persona acts on, unless it is the board's own."""
    from kernel.next_order import mine

    s = next((s for s in mine(project, persona) if not (step.get("card") and s.get("card") == step["card"])), None)
    if s is None:
        return None
    return {"title": s["label"], "why": f"{s['why']} (before {step['title']})", "task": None,
            "action": _action(s), "from": "start_here", "board": step["title"],
            **({"card": s["card"]} if s.get("card") else {})}


def _health_first(project: Any, step: dict[str, Any], persona: str | None) -> dict[str, Any]:
    """Health's setup fix first, for whoever sets the project up: never ahead of a business owner's own decision,
    and another area's P2 never ahead of the board's own step (it waits in Start here and Rihma suggests)."""
    from kernel.start_here_facts import health_step, leads

    if persona not in SETS_UP:
        return step
    s = health_step(project, lambda sid, label, why, route, control, **more: {"label": label, "why": why,
                                                                              "route": route, "control": control,
                                                                              "fix": more.get("fix")})
    if s is None or not leads(s):
        return step
    return {"title": s["label"], "why": f"{s['why']} (before {step['title']})", "task": None,
            "action": _action(s), "from": "start_here", "board": step["title"]}


__all__ = ["lead"]
