"""Changing what a project should have (FR-RDY1-AC-4): a person overrides the expected level of an area, for every
project (``home``) or for one project, signed, with a reason, ledgered, previewed first and undone in one step.

Each scope keeps its own ``readiness.json`` (the home's in Rihmasto's own records, a project's in the project): the
level per area with who set it, why and when, and the changes made so far (so Undo puts the last one back). Every
change is recorded in that scope's ledger as ``readiness_expectation_set`` (or ``readiness_expectation_undone``).
``inherit`` gives an area back to the wider scope. Proportional governance: nothing waits on a second person, and
nothing is gated by a readiness level: it only says now vs should.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.learn import factory_project
from kernel.people import is_person
from kernel.readiness import AREA_WORD, AREAS, LEVELS

FILE = "readiness.json"
EVENT, UNDONE = "readiness_expectation_set", "readiness_expectation_undone"
SETTERS = ("developer", "product_owner", "business_owner", "it")
INHERIT = "inherit"
KEPT = 20      # changes kept for Undo


def _store(factory: Any, project: Any, create: bool = False) -> Any:
    return project if project is not None else factory_project(factory, create=create)


def _doc(store: Any) -> dict[str, Any]:
    """A scope's readiness record; none yet (or one that is not a record) reads as empty."""
    if store is None:
        return {}
    doc = store.read(FILE, {})
    return doc if isinstance(doc, dict) else {}


def levels(factory: Any, project: Any) -> dict[str, dict[str, Any]]:
    """The levels set in one scope (``project`` None: all projects), each with who, why and when."""
    kept = _doc(_store(factory, project)).get("levels") or {}
    return {a: v for a, v in kept.items() if a in AREAS and isinstance(v, dict) and v.get("level") in LEVELS}


def check(area: Any, level: Any) -> tuple[str, str]:
    if area not in AREAS:
        raise ValueError(f"an area is one of {', '.join(AREAS)}, got {area!r}")
    if level not in (*LEVELS, INHERIT):
        raise ValueError(f"a level is one of {', '.join((*LEVELS, INHERIT))}, got {level!r}")
    return str(area), str(level)


def check_setter(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person; what a project should have is set by a named person")
    if persona not in SETTERS:
        raise DecisionRefused(f"a {persona} may not set what a project should have; {', '.join(SETTERS)} may")


def _following(factory: Any, area: str) -> list[Any]:
    """The projects that follow all projects' level of an area (no level of their own)."""
    from kernel.learn import FACTORY_PID

    return [p for p in factory.projects() if p.pid != FACTORY_PID and area not in levels(factory, p)]


def _moves(factory: Any, project: Any, area: str, to: str | None) -> list[dict[str, Any]]:
    """What moves: each project whose expected level or cell in this area changes, from and to."""
    from kernel import readiness, readiness_now, readiness_score

    out = []
    for p in [project] if project is not None else _following(factory, area):
        try:
            should = readiness.expected(factory, p)[area]
            wider = None if project is None else (levels(factory, None).get(area) or {}).get("level")
            after = to or wider or should["default"]
            now = readiness_now.now(p)[area]
        except Exception:  # noqa: BLE001 - a project that cannot be read is said, never skipped silently
            out.append({"project": p.pid, "said": f"{p.meta.get('title') or p.pid}: could not be read"})
            continue
        before = readiness_score.state(now["level"], should["level"])
        later = readiness_score.state(now["level"], after)
        if (should["level"], before) != (after, later):
            out.append({"project": p.pid, "from": should["level"], "to": after, "cell_from": before, "cell_to": later,
                        "said": f"{p.meta.get('title') or p.pid}: {should['level']} to {after}; its cell {before} to "
                                f"{later}"})
    return out


def preview(factory: Any, project: Any, area: Any, level: Any) -> dict[str, Any]:
    """What a change would do before it is made: the level from and to in that scope, and each project whose cell
    moves. It records nothing."""
    area, level = check(area, level)
    kept = levels(factory, project).get(area)
    to = None if level == INHERIT else level
    scope = "project" if project is not None else "home"
    who = "this project" if project is not None else "every project that follows all projects"
    moves = _moves(factory, project, area, to)
    moved = "; ".join(m["said"] for m in moves) + "." if moves else "No cell moves."
    was = (kept or {}).get("level") or "not set here"
    said = f"{AREA_WORD[area]}: {was} to {to or 'the wider scope'} for {who}. {moved}"
    return {"scope": scope, "area": area, "from": (kept or {}).get("level"), "to": to, "moves": moves, "said": said,
            "changes": (kept or {}).get("level") != to,
            "note": "nothing is gated by it: it only says what the project should have"}


def set_level(factory: Any, project: Any, area: Any, level: Any, *, person: str, persona: str,
              reason: str = "") -> dict[str, Any]:
    """Set (or give back, ``inherit``) the expected level of an area in one scope, signed and ledgered."""
    check_setter(person, persona)
    seen = preview(factory, project, area, level)
    said = " ".join(str(reason or "").split())[:300]
    if not seen["changes"]:
        return seen | {"changed": False}
    if not said:
        raise ValueError("give a reason: it is recorded with the change, for whoever reads it later")
    store = _store(factory, project, create=True)
    doc = _doc(store)
    lv = doc.setdefault("levels", {})
    at = factory.clock.stamp()
    doc.setdefault("changes", []).append({"area": seen["area"], "before": lv.get(seen["area"]), "at": at,
                                          "person": person})
    doc["changes"] = doc["changes"][-KEPT:]
    if seen["to"] is None:
        lv.pop(seen["area"], None)
    else:
        lv[seen["area"]] = {"level": seen["to"], "reason": said, "person": person, "persona": persona, "at": at}
    store.write(FILE, doc)
    store.log(EVENT, {"scope": seen["scope"], "area": seen["area"], "from": seen["from"], "to": seen["to"],
                      "moves": seen["moves"][:20], "person": person, "persona": persona, "reason": said})
    return seen | {"changed": True, "undo": True}


def undo(factory: Any, project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Put back the last change in this scope, signed and ledgered."""
    check_setter(person, persona)
    store = _store(factory, project)
    doc = _doc(store)
    changes = doc.get("changes") or []
    if store is None or not changes:
        raise ValueError("nothing to undo here: no change of what a project should have was made in this scope")
    last = changes.pop()
    lv = doc.setdefault("levels", {})
    gone = lv.get(last["area"])
    if last.get("before"):
        lv[last["area"]] = last["before"]
    else:
        lv.pop(last["area"], None)
    store.write(FILE, doc)
    back = (last.get("before") or {}).get("level")
    store.log(UNDONE, {"scope": "project" if project is not None else "home", "area": last["area"],
                       "from": (gone or {}).get("level"), "to": back, "person": person, "persona": persona})
    return {"scope": "project" if project is not None else "home", "area": last["area"], "to": back,
            "undone": True, "said": f"{AREA_WORD[last['area']]} is back to {back or 'the wider scope'}."}


def can_undo(factory: Any, project: Any) -> bool:
    """Whether this scope has a recorded change left to undo."""
    return bool(_doc(_store(factory, project)).get("changes"))


def history(factory: Any, project: Any, limit: int = 10) -> list[dict[str, Any]]:
    store = _store(factory, project)
    if store is None:
        return []
    rows = [{"at": r["event"].get("at"), "kind": r["event"]["kind"], **r["event"]["payload"]}
            for r in store.ledger().of_kind(EVENT, UNDONE)]
    return rows[-limit:][::-1]
