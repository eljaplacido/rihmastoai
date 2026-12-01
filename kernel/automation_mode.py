"""Audit and trace only, or enforce and apply: what the automations may do on a project (FR-AUM1).

The owner (2026-11-30): per area, a choice to only audit and trace, or to enforce and apply. For the automations a
project's mode is one of:

- ``apply`` (the default): each automation that reaches the project acts, with its owner's rights;
- ``audit``: each automation that reaches the project only records what it would have done (``would``, as a dry
  run does) and changes nothing there. Its runs, traces and the coverage stay as they are, so a person can watch
  what would happen before letting it act.

The mode is kept with the project's records (``automation_mode.json``) and changed by a named person who holds a
persona on the project, recorded in its ledger (``automation_mode_set``). The scheduled checks are Health's and
only read, so the mode does not touch them.
"""

from __future__ import annotations

from typing import Any

from kernel.store import updating_json

FILE = "automation_mode.json"
# Who may choose: whoever may have an automation move or watch the work, and IT (cockpit/solo_routes.py NEEDS).
MAY = ("business_owner", "product_owner", "developer", "it", "operations")
MODES = {"apply": "Enforce and apply: automations act on this project with their owner's rights",
         "audit": "Audit and trace only: automations record what they would do here, and change nothing"}


def mode(project: Any) -> str:
    """The project's mode: audit or apply."""
    kept = project.read(FILE, {}) or {}
    return "audit" if kept.get("mode") == "audit" else "apply"


def audit_only(factory: Any, pid: str | None) -> bool:
    """Whether an automation firing on this project only records what it would do."""
    if not pid or str(pid).startswith("_"):
        return False
    try:
        return mode(factory.project(pid)) == "audit"
    except KeyError:
        return False


def view(project: Any) -> dict[str, Any]:
    kept = project.read(FILE, {}) or {}
    m = mode(project)
    return {"mode": m, "said": MODES[m], "by": kept.get("by"), "at": kept.get("at"),
            "modes": [{"id": k, "said": v} for k, v in MODES.items()]}


def set_mode(project: Any, value: str, *, person: str, persona: str) -> dict[str, Any]:
    """Set the project's mode, signed by a person who holds the persona on it."""
    from kernel.access import require
    from kernel.automations import AutomationRefused
    from kernel.people import PERSONAS, is_person

    if value not in MODES:
        raise ValueError(f"the mode is one of {', '.join(MODES)}")
    if not is_person(person) or persona not in PERSONAS:
        raise AutomationRefused("the automations' mode is set by a named person with a persona")
    if persona not in MAY:
        raise AutomationRefused(f"a {persona} may not set what the automations may do (may: {', '.join(MAY)})")
    if project.pid.startswith("_"):
        raise ValueError("Rihmasto's own records have no automations' mode")
    require(project, person, persona)
    before = mode(project)
    with updating_json(project.path(FILE), {}) as kept:
        kept.update(mode=value, by=person, persona=persona, at=project.factory.clock.stamp())
    project.log("automation_mode_set", {"mode": value, "before": before, "person": person, "persona": persona})
    return view(project)


__all__ = ["FILE", "MAY", "MODES", "audit_only", "mode", "set_mode", "view"]
