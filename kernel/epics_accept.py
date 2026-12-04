"""Accepting an epic (FR-S2-AC-6): the customer's wish said done by the person who owns it.

An epic is open from its creation (kernel/epics.py). A product owner or business owner accepts it when what was
asked is there: ``accept`` reads the evidence state of every criterion of the requirements under it
(kernel/status.py ``evidence``: verified, held out, claimed, failing, not measured) and refuses while any is failing
or not measured, unless the person says why they accept it anyway ("accepted with gaps": said and recorded). It is
recorded as ``epic_accepted`` with the counts, signed by the person and persona; ``reopen`` undoes it
(``epic_reopened``), with the acceptance kept in the epic's history. Nobody else accepts: not an agent, not a
developer. Reading the counts (``criteria``) writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.epics import FILE, EpicRefused, epics
from kernel.people import is_person
from kernel.store import updating_json

ACCEPTERS = ("product_owner", "business_owner")
STATES = ("verified", "held_out", "claimed", "failing", "not_measured")
GAPS = ("failing", "not_measured")
MAX_REASON = 500


def _signed(person: str, persona: str, what: str) -> None:
    if not is_person(person):
        raise EpicRefused(f"{person!r} is not a person: a person {what} an epic, an agent proposes it")
    if persona not in ACCEPTERS:
        raise EpicRefused(f"a product owner or business owner {what} an epic, not a {persona.replace('_', ' ')}")


def evidence_rows(project: Any) -> list[dict[str, Any]]:
    """Every criterion's evidence state (kernel/status.py), or none before the contract is compiled."""
    from kernel.status import evidence

    return evidence(project) if project.path("contract.json").exists() else []


def criteria(project: Any, epic: dict[str, Any], every: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The evidence state of each criterion under the epic, counted; an epic with none is not measured at all."""
    held = {r["id"] if isinstance(r, dict) else r for r in epic.get("requirements") or []}
    rows = [r for r in (evidence_rows(project) if every is None else every) if r["requirement"] in held]
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in STATES}
    gaps = [r["criterion"] for r in rows if r["state"] in GAPS]
    out = {"counts": counts, "total": len(rows), "gaps": gaps, "measured": bool(rows),
           "rows": [{"criterion": r["criterion"], "requirement": r["requirement"], "state": r["state"]}
                    for r in rows]}
    if not rows:
        out.update(why="no criterion rests on the requirements under it yet",
                   how="put requirements under it, and let the contract give them criteria")
    return out


def _said(c: dict[str, Any]) -> str:
    parts = [f"{c['counts'][s]} {s.replace('_', ' ')}" for s in STATES if c["counts"][s]]
    return ", ".join(parts) or "no criterion yet"


def accept(project: Any, eid: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Accept epic ``eid``; refused while a criterion is failing or not measured, unless ``reason`` says why."""
    _signed(person, persona, "accepts")
    why = " ".join(str(reason or "").split())[:MAX_REASON]
    epic = next((e for e in epics(project) if e["id"] == eid), None)
    if epic is None:
        raise ValueError(f"no epic {eid} in this project")
    if epic.get("state") == "accepted":
        raise ValueError(f"{eid} is already accepted: reopen it first to accept it again")
    c = criteria(project, epic)
    gaps = bool(c["gaps"]) or not c["measured"]
    if gaps and not why:
        raise ValueError(f"{eid} has {_said(c)}: a criterion failing or not measured is a gap; accept it with gaps "
                         "by saying why, or wait until they are verified")
    record = {"by": {"person": person, "persona": persona}, "at": project.factory.clock.stamp(),
              "counts": c["counts"], "with_gaps": gaps, **({"reason": why} if why else {})}
    with updating_json(project.path(FILE), []) as items:
        target = next(x for x in items if isinstance(x, dict) and x.get("id") == eid)
        target["state"] = "accepted"
        target["accepted"] = record
        out = dict(target)
    project.log("epic_accepted", {"id": eid, "counts": c["counts"], "with_gaps": gaps, "gaps": c["gaps"][:50],
                                  **({"reason": why} if why else {}), "person": person, "persona": persona})
    return {"epic": out, "criteria": c, "with_gaps": gaps}


def reopen(project: Any, eid: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Reopen an accepted epic: its acceptance moves to its history, recorded as ``epic_reopened``."""
    _signed(person, persona, "reopens")
    why = " ".join(str(reason or "").split())[:MAX_REASON]
    with updating_json(project.path(FILE), []) as items:
        target = next((x for x in items if isinstance(x, dict) and x.get("id") == eid), None)
        if target is None:
            raise ValueError(f"no epic {eid} in this project")
        if target.get("state") != "accepted":
            raise ValueError(f"{eid} is not accepted, so there is nothing to reopen")
        target.setdefault("history", []).append(target.pop("accepted", None))
        target["state"] = "open"
        out = dict(target)
    project.log("epic_reopened", {"id": eid, **({"reason": why} if why else {}), "person": person,
                                  "persona": persona})
    return {"epic": out}


OPS = {"accept_epic": ("Accept an epic", "POST", "/api/projects/{pid}/epics/{epic}/accept", ("epic",), ("reason",),
                       "epic_accept"),
       "reopen_epic": ("Reopen an accepted epic", "POST", "/api/projects/{pid}/epics/{epic}/reopen", ("epic",),
                       ("reason",), "epic_reopen")}

__all__ = ["ACCEPTERS", "OPS", "accept", "criteria", "evidence_rows", "reopen"]
