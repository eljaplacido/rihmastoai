"""External research on a schedule (M-014, FR-RSH1): the automation action ``run_research`` and the template "Weekly
external research", registered into the automations by kernel/automations_more.register.

The action runs kernel/research.run with its owner's rights on the firing's project (or on Rihmasto itself), no model
(the scheduler has none), and records ``research_ran`` with its mode. A run whose sources could not be read is not
measured, never failed. ``schedule`` sets the weekly automation for a project from the Research card or Ask Rihma,
signed by the person; ``scheduled`` says whether one is set.
"""

from __future__ import annotations

from typing import Any

from kernel.people import PERSONAS

ACTION = {"run_research": {"label": "read the external research sources for a topic (Research)",
                           "personas": PERSONAS, "per_project": True}}
WHEN = "mon 06:00"
TEMPLATE: dict[str, Any] = {"id": "weekly_research", "label": "Weekly external research", "needs": ["project"],
            "about": "Every Monday, read the public sources for a topic (releases, specifications, advisories) and say "
                     "what is new since the last read, with its address. A person promotes what matters to a change.",
            "draft": {"name": "Weekly external research", "trigger": {"kind": "schedule", "weekly": WHEN},
                      "action": {"kind": "run_research", "topic": "integrations_radar"},
                      "scope": {"kind": "project", "projects": []}}}


def _fields(factory: Any, a: dict[str, Any]) -> dict[str, Any]:
    from kernel.research import TOPICS

    topic = str(a.get("topic") or "integrations_radar")
    if topic not in TOPICS:
        raise ValueError(f"run_research names a topic: one of {', '.join(TOPICS)}")
    return {"topic": topic}


def handle(factory: Any, a: dict[str, Any], f: dict[str, Any], tools: Any) -> dict[str, Any]:
    """The automation's run: research with its owner's rights; the outcome and mode for the automation's history."""
    from kernel import research
    from kernel.canon import DecisionRefused
    from kernel.learn import FACTORY_PID, factory_project

    pid = f.get("project") or FACTORY_PID
    project = factory_project(factory) if pid == FACTORY_PID else factory.project(pid)
    owner, topic = a["owner"], a["action"].get("topic") or "integrations_radar"
    try:
        rep = research.run(factory, project, topic=topic, person=owner["person"], persona=owner["persona"],
                           via=f"automation {a['id']}")
    except (DecisionRefused, ValueError) as exc:
        return {"outcome": "refused", "detail": str(exc)[:300], "refs": {"topic": topic}}
    refs = {"report": rep["id"], "mode": rep["mode"]}
    if rep["mode"] == "not_measured":
        return {"outcome": "not_measured", "detail": rep["summary"][:300], "refs": refs}
    return {"outcome": "done", "detail": f"{rep['id']} ({rep['mode']}): {rep['summary']}"[:300], "refs": refs}


def register(automations: Any, actions: Any) -> None:
    """Add run_research to the automations' allow-list, its fields, its handler and its template (idempotent)."""
    automations.ACTIONS.update(ACTION)
    automations._ACTION_FIELDS["run_research"] = _fields
    if hasattr(actions, "HANDLERS"):
        actions.HANDLERS["run_research"] = handle


def scheduled(factory: Any, pid: str) -> dict[str, Any] | None:
    from kernel import automations

    return next((a for a in automations.automations(factory) if a["action"]["kind"] == "run_research"
                 and a.get("state") == "active" and pid in ((a.get("scope") or {}).get("projects") or [])), None)


def schedule(factory: Any, pid: str, *, topic: str, person: str, persona: str) -> dict[str, Any]:
    """Set the weekly research automation on a project (one per project: a second is refused with the first named)."""
    from kernel import automations

    have = scheduled(factory, pid)
    if have is not None:
        return {"automation": have, "said": f"Research already runs weekly here ({have['id']}): change it on "
                                            "Automations.", "new": False}
    draft: dict[str, Any] = {**TEMPLATE["draft"], "action": {"kind": "run_research", "topic": topic},
                             "scope": {"kind": "project", "projects": [pid]},
                             "name": f"Weekly external research ({topic})"}
    origin = {"via": "template", "ref": TEMPLATE["id"], "project": None if pid.startswith("_") else pid}
    a = automations.add(factory, draft, person=person, persona=persona, origin=origin)
    return {"automation": a, "said": f"Research on {topic} runs every Monday at 06:00 UTC ({a['id']}).", "new": True}


def scope_source(factory: Any, project: Any) -> str:
    """Where research's setting in force comes from (kernel/scope_table.py): this project's weekly schedule, the
    platform's sources set by IT or the AI architect, or the shipped defaults."""
    from kernel import research_sources

    if project is not None and scheduled(factory, project.pid):
        return "project"
    return "home" if research_sources.catalogue(factory).get("set_by") else "default"


__all__ = ["ACTION", "TEMPLATE", "handle", "register", "schedule", "scheduled", "scope_source"]
