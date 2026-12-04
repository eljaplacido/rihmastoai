"""Stage 8, maintain and evolve (FR-STG8, D-0021): when a project in production enters it, and who moves it.

A promotion to production lands a project at stage 7, deploy and measure (FR-Q7-AC-1 stays true). It enters stage 8
once its production release is live **and measured**:

- **by rule** (``enter_if_due``): the first production probe round that passes after the promotion, on the release
  that was promoted (kernel/operate.py ``tick`` calls it after every passing round). A round that could not measure
  (a sign-in turned the probes away) is not a pass: the project stays at 7, never moved on a guess;
- **by a person** (``enter``): "Move to maintain", signed with a reason, from the cockpit's Maintain view, Ask Rihma
  (``move_to_maintain``) or ``rihmasto maintain enter``. It needs a production release; whether that release was
  measured is recorded with the move, so the record says what the person knew.

Either move is one ``stage_changed`` record in the project's ledger, from 7 to 8, with why and who (a rule names the
probe that passed). A project adopted to be maintained (kernel/adopt.py, intent ``maintain``) starts at 8. A new
release promoted later lands at 7 again and comes back to 8 the same way: in maintain, changes still go round the
change loop (build, gate, delivery), and every change is measured before the project is said to be in service again.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import Project, read_json

MAINTAIN = 8
MEASURED = 7
# Who moves a project into maintain by hand: those who decide it is in service.
MOVERS = ("business_owner", "product_owner", "developer", "it", "operations")
PRODUCTION = "production"


class MaintainRefused(DecisionRefused):
    """A move to maintain the rules refuse: the reason says which."""


def promoted(project: Project) -> dict[str, Any] | None:
    """The newest release promoted to production, or None."""
    from kernel.deliver import releases

    found = [r for r in releases(project) if (r.get("promoted") or {}).get("environment") == PRODUCTION]
    return found[-1] if found else None


def probes(project: Project) -> list[dict[str, Any]]:
    """The production probe rounds of the current slot, oldest first (kernel/operate.py ``probe``)."""
    path = project.path("ops", "probes.jsonl")
    if not path.exists():
        return []
    import json

    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("environment") == PRODUCTION and row.get("slot", "current") == "current":
            rows.append(row)
    return rows


def measured_by(project: Project, rel: dict[str, Any]) -> dict[str, Any] | None:
    """The first production probe round that passed on ``rel`` after its promotion, or None."""
    since = str((rel.get("promoted") or {}).get("at") or "")
    return next((r for r in probes(project) if r.get("release") == rel.get("release") and r.get("verdict") == "passed"
                 and str(r.get("at") or "") >= since), None)


def due(project: Project) -> str | None:
    """Why the project does not enter maintain by rule now, or None when it does."""
    stage = project.meta.get("stage", 1)
    if stage == MAINTAIN:
        return "it is already in maintain and evolve (stage 8)"
    if stage != MEASURED:
        return f"it is at stage {stage}: a project enters maintain from stage 7, once its production release runs"
    rel = promoted(project)
    if rel is None:
        return "no release was promoted to production yet"
    if measured_by(project, rel) is None:
        return (f"release {rel['release']} runs in production but is not measured yet: the first production probe "
                "round that passes moves it")
    return None


def _move(project: Project, why: str, record: dict[str, Any]) -> dict[str, Any]:
    before = project.meta.get("stage")
    project.update_meta(stage=MAINTAIN)
    entry = {"from": before, "to": MAINTAIN, "why": why, **record}
    project.log("stage_changed", entry)
    return {"project": project.pid, "stage": MAINTAIN, "moved": True, **entry}


def enter_if_due(project: Project, probe: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Move a stage-7 project whose production release just passed a probe round into maintain; None when not due.
    ``probe`` is the round that passed, when the caller has it (kernel/operate.py ``tick``)."""
    if project.pid.startswith("_") or project.meta.get("archived") or due(project) is not None:
        return None
    rel = promoted(project) or {}
    seen = probe or measured_by(project, rel) or {}
    why = (f"release {rel.get('release')} runs in production and its probe round at {seen.get('at')} passed "
           f"({seen.get('checks', '?')} checks): in service, changes come through the change loop")
    return _move(project, why, {"release": rel.get("release"), "by": "rule", "probe_at": seen.get("at")})


def enter(project: Project, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """A person moves a project with a production release into maintain, signed with a reason."""
    from kernel.access import require

    if not is_person(person):
        raise MaintainRefused(f"{person!r} is not a person: a named person moves a project into maintain")
    if persona not in PERSONAS or persona not in MOVERS:
        raise MaintainRefused(f"a {persona} may not move a project into maintain (may: {', '.join(MOVERS)})")
    why = str(reason or "").strip()[:500]
    if not why:
        raise MaintainRefused("say why it is in service now: the reason is recorded with the move")
    stage = project.meta.get("stage", 1)
    if stage == MAINTAIN:
        raise MaintainRefused(f"{project.pid} is already in maintain and evolve (stage 8)")
    rel = promoted(project)
    if stage != MEASURED or rel is None:
        raise MaintainRefused(f"{project.pid} is at stage {stage} with no release in production: it enters maintain "
                              "once a release is promoted to production (stage 7)")
    require(project, person, persona)
    seen = measured_by(project, rel)
    return _move(project, why, {"release": rel["release"], "by": "person", "person": person, "persona": persona,
                                "measured": bool(seen), "probe_at": (seen or {}).get("at")})


def last_entry(project: Project) -> dict[str, Any] | None:
    """The record of the newest move into maintain, or None."""
    rows = [r for r in project.ledger().of_kind("stage_changed") if r["event"]["payload"].get("to") == MAINTAIN]
    if not rows:
        return None
    rec = rows[-1]
    return {**rec["event"]["payload"], "at": rec["event"].get("at")}


def canary_records(project: Project) -> list[dict[str, Any]]:
    """Each release's canary decision with the confidence sequence read beside it (kernel/canary_cs.py), newest
    first."""
    folder = project.path("ops", "canary")
    found = [read_json(p) for p in folder.glob("*.json")] if folder.exists() else []
    return sorted((r for r in found if isinstance(r, dict)), key=lambda r: -int(r.get("release") or 0))
