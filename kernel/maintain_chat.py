"""Ask Rihma about a project in service (FR-STG8): its stage-8 health, moving it into maintain, and retiring it.

- "how is it in service", "how is it doing in production", "what does maintain mean here" (Finnish "miten palvelu
  voi", "ylläpito"): kernel/stage8.py ``maintain_health`` in words: incidents open, updates waiting, changes in
  flight, the last release's age and whether its evidence still holds (not measured is said so), and the steps by rule;
  "Move to maintain" is proposed when its production release passed a probe, and maintenance automations that are
  suggested and not set up are proposed one by one (``accept_suggestion``);
- "move it to maintain", "it is in service now" ("siirrä ylläpitoon"): ``move_to_maintain``, signed with the reason;
- "retire this project because ..." ("poista käytöstä"): ``retire_project``; with no reason, the answer asks for one.

A persona whose act it is not is told whose it is. Nothing is written here.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do import offer, op, out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "move_to_maintain": ("Move the project into maintain and evolve (stage 8)", "POST",
                         "/api/projects/{pid}/maintain/enter", ("reason",), ("reason",), "stage_maintain"),
    "retire_project": ("Retire the project (out of service, archived with its records)", "POST",
                       "/api/projects/{pid}/retire", ("reason",), ("reason",), "maintain_retire"),
}
HEALTH = re.compile(r"\bhow\s+is\s+(?:it|this|the\s+(?:project|service))\s+(?:doing\s+)?(?:in\s+service|in\s+"
                    r"production|running\s+in\s+production)\b|\bwhat\s+does\s+maintain\w*\s+mean\b|\b(?:stage\s+8|"
                    r"maintain\s+and\s+evolve)\b|\bmiten\s+palvelu\s+voi\b|\bylläpi\w*\s+tila", re.I)
ENTER = re.compile(r"\b(?:move|put)\s+(?:it|this(?:\s+project)?|the\s+project)\s+(?:in)?to\s+maintain\w*\b|\bit\s+is\s+"
                   r"in\s+service\s+now\b|\bsiirrä\s+(?:se\s+|projekti\s+)?ylläpitoon\b", re.I)
RETIRE = re.compile(r"^\W*(?:please\s+)?(?:retire|decommission)\s+(?:it|this(?:\s+project)?|the\s+(?:project|service))"
                    r"\b|\bpoista\s+(?:se\s+|projekti\s+|palvelu\s+)?käytöstä\b", re.I)
BECAUSE = re.compile(r"\b(?:because|since|koska)\s+(?P<r>.{3,300})$", re.I)


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/maintain"


def _reason(q: str) -> str | None:
    m = BECAUSE.search(q)
    return m.group("r").strip().rstrip(".") if m else None


def _whose(persona: str, may: tuple[str, ...]) -> str | None:
    if persona in may:
        return None
    return (f"that is for the {' or '.join(m.replace('_', ' ') for m in may)} persona, not "
            f"{persona.replace('_', ' ')}: switch persona in the person chip, or ask one of them")


def _lines(h: dict[str, Any]) -> list[str]:
    def count(part: dict[str, Any], what: str) -> str:
        return f"{what}: not measured ({part.get('why')})" if part.get("state") != "measured" else \
            f"{what}: {part['count']}"

    rel = h["release"]
    said = (f"release {rel['release']}, {rel.get('age_days')} days in production, its evidence {rel['evidence']} "
            f"({rel['why']})" if rel.get("release") is not None else f"release: {rel.get('why')}")
    return [count(h["incidents"], "incidents open"), count(h["updates"], "updates waiting"),
            count(h["changes"], "changes in flight"), said]


def health(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import automations, stage8
    from kernel.maintain_stage import MOVERS

    h = stage8.maintain_health(factory, project)
    where = ("in maintain and evolve (stage 8)" if h["in_maintain"] else f"at stage {h['stage']}")
    head = f"{project.meta.get('title')} is {where}: " + "; ".join(_lines(h)) + "."
    steps = "; ".join(n["why"] for n in h["next"][:3])
    made = []
    if any(n["step"] == "move_to_maintain" for n in h["next"]) and not _whose(persona, MOVERS):
        made.append(op(factory, "move_to_maintain", {"reason": "its production release passed a probe round"},
                       persona, project, "Move it into maintain and evolve"))
    offered = [x for x in h["automations"].get("items") or [] if x["state"] == "offered"
               and persona in (automations.ACTIONS.get(x.get("action") or "") or {}).get("personas", ())]
    for s in offered[:2]:
        made.append(op(factory, "accept_suggestion", {"suggestion": s["id"]}, persona, project, s["label"]))
    text = f"{head} Next: {steps}."
    return offer(text, made, _route(project), "maintain_health") if made else out(text, _route(project),
                                                                                  "maintain_health")


def enter(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.maintain_stage import MAINTAIN, MEASURED, MOVERS, due, promoted

    stage = project.meta.get("stage", 1)
    if stage == MAINTAIN:
        return out(f"{project.meta.get('title')} is already in maintain and evolve (stage 8).", _route(project),
                   "stage_maintain")
    if stage != MEASURED or promoted(project) is None:
        return out(f"{project.meta.get('title')} is at stage {stage} with no release in production: it enters "
                   "maintain once a release is promoted to production and measured.", _route(project),
                   "stage_maintain")
    whose = _whose(persona, MOVERS)
    if whose:
        return out(f"Moving it into maintain: {whose}.", _route(project), "stage_maintain")
    measured = due(project) is None
    head = ("Its production release passed a probe round." if measured else
            "Its production release is not measured yet: the move records that you moved it before a probe passed.")
    return offer(head, [op(factory, "move_to_maintain", {"reason": _reason(q) or f"asked Rihma: {q.strip()[:200]}"},
                           persona, project, "Move it into maintain and evolve")], _route(project), "stage_maintain")


def retire(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.stage8 import RETIRERS

    if project.meta.get("stage", 1) < 7:
        return out(f"{project.meta.get('title')} is not in service (stage {project.meta.get('stage')}): archive it "
                   "instead (Archive the project).", f"#/p/{project.pid}/overview", "archive_project")
    whose = _whose(persona, RETIRERS)
    if whose:
        return out(f"Retiring it: {whose}.", _route(project), "maintain_retire")
    reason = _reason(q)
    if not reason:
        return out('Say why it is retired, "retire it because ...": the reason is kept with its records. Retiring '
                   "archives it: hidden from the lists, read-only, restorable.", _route(project), "maintain_retire")
    return offer(f"Retiring {project.meta.get('title')} records why and archives it, its records kept.",
                 [op(factory, "retire_project", {"reason": reason}, persona, project, "Retire the project")],
                 _route(project), "maintain_retire")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    which = RETIRE if RETIRE.search(q) else ENTER if ENTER.search(q) else HEALTH if HEALTH.search(q) else None
    if which is None:
        return None
    if project is None or project.pid.startswith("_"):
        return out("Maintain and evolve is a project's stage: open the project, then ask again.", "#/projects", None)
    if which is RETIRE:
        return retire(factory, project, persona, q)
    if which is ENTER:
        return enter(factory, project, persona, q)
    return health(factory, project, persona)
