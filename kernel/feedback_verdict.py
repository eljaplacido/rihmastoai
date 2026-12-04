"""A person's verdict on a feedback item (M-105, FR-FBL2): it works and is closed, it is closed without a fix, or it is
opened again.

kernel/feedback_loop.py moves an item received, being fixed, fixed and won't fix; an agent or a person takes and fixes
it, a person says won't fix. What only a person says is here, signed with their persona and in the factory's ledger as
``feedback_state`` with ``how``:

- **confirm**: a fixed item (marked by hand, or read from the commit that names it) works: it is **closed**, its fix
  ``confirmed`` by that person (``how: confirmed``). Only a person confirms; an agent's word never closes an item;
- **close**: a received or being-fixed item is closed without a fix, with the reason (a duplicate, no longer
  relevant) (``how: closed``);
- **reopen**: a fixed, won't-fix or closed item goes back to **received**, with what still happens; its earlier fix is
  kept under ``fixes_before`` and no longer read from the old commit (kernel/feedback_commits.py derived leaves an
  item a person moved after the commit alone) (``how: reopened``).

Every write goes through the same list kernel/feedback.py keeps (``heal/feedback.json``).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import incidents as inc
from kernel.feedback import _path
from kernel.feedback_loop import LoopRefused, view
from kernel.people import PERSONAS, is_person
from kernel.store import Factory, updating_json
from kernel.text_clean import clean

CLOSED = "closed"
VERBS = ("confirm", "close", "reopen")
CLOSABLE = ("received", "being fixed")
REOPENABLE = ("fixed", "won't fix", CLOSED)


_AGENT = re.compile(r"^\S+ for \S", re.I)    # "claude-code for Aino": an agent acting for a person (mcp/)


def _person(person: str, persona: str) -> str:
    who = str(person or "").strip()
    if not is_person(who) or persona not in PERSONAS or _AGENT.match(who):
        raise LoopRefused(f"{who or 'nobody'!r} is not a person with a persona: only a person closes or reopens "
                          "feedback")
    return who


def _note(note: str, what: str) -> str:
    said = clean(inc.mask_text(str(note or "").strip(), 600))
    if not said:
        raise LoopRefused(what)
    return said


def _move(factory: Factory, fid: str, how: str, apply: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Read the item as it stands, let ``apply`` change it (or refuse), keep it with its history and ledger it."""
    now = factory.clock.stamp()
    with updating_json(_path(factory), {"items": [], "proposals": []}) as doc:
        item = next((i for i in doc["items"] if i.get("id") == str(fid).upper()), None)
        if item is None:
            raise LoopRefused(f"no feedback {fid}")
        apply(item, view(item), now)
        item.setdefault("history", []).append({"state": item["state"], "at": now, "by": person, "how": how})
    inc.ledger_of(factory, None).log("feedback_state", {"id": item["id"], "state": item["state"], "how": how,
                                                       "by": person, "persona": persona,
                                                       "commit": (item.get("fix") or {}).get("commit")})
    return view(item)


def confirm(factory: Factory, fid: str, *, person: str, persona: str, note: str = "") -> dict[str, Any]:
    """It works: a fixed item is closed with its fix confirmed by the person."""
    who = _person(person, persona)
    said = clean(inc.mask_text(str(note or "").strip(), 600))

    def apply(item: dict[str, Any], seen: dict[str, Any], now: str) -> None:
        if seen["state"] != "fixed":
            raise LoopRefused(f"{item['id']} is {seen['state']}, not fixed: only a fix is confirmed")
        fix = {k: v for k, v in (seen.get("fix") or {}).items() if k != "confirmed"}
        item.update(state=CLOSED, fix=fix | {"confirmed": True, "confirmed_by": who, "confirmed_at": now})
        if said:
            item["note"] = said
    return _move(factory, fid, "confirmed", apply, person=who, persona=persona)


def close(factory: Factory, fid: str, *, person: str, persona: str, note: str) -> dict[str, Any]:
    """Closed without a fix, with why (a duplicate, no longer relevant)."""
    who = _person(person, persona)
    said = _note(note, "say why it is closed without a fix: a duplicate, or no longer relevant")

    def apply(item: dict[str, Any], seen: dict[str, Any], now: str) -> None:
        if seen["state"] not in CLOSABLE:
            raise LoopRefused(f"{item['id']} is {seen['state']}: only a received or being-fixed item is closed "
                              "without a fix (a fixed one is confirmed)")
        item.update(state=CLOSED, note=said)
    return _move(factory, fid, "closed", apply, person=who, persona=persona)


def reopen(factory: Factory, fid: str, *, person: str, persona: str, note: str) -> dict[str, Any]:
    """Back to received, with what still happens; the earlier fix is kept under fixes_before."""
    who = _person(person, persona)
    said = _note(note, "say what still happens: it is kept with the item")

    def apply(item: dict[str, Any], seen: dict[str, Any], now: str) -> None:
        if seen["state"] not in REOPENABLE:
            raise LoopRefused(f"{item['id']} is {seen['state']}: it is open already")
        if seen.get("fix"):
            item.setdefault("fixes_before", []).append(seen["fix"])
        item.pop("fix", None)
        item.update(state="received", note=said)
    return _move(factory, fid, "reopened", apply, person=who, persona=persona)


def act(factory: Factory, fid: str, verb: str, *, person: str, persona: str, note: str = "") -> dict[str, Any]:
    """The item's route with ``state`` confirm, close or reopen (cockpit/evolution_routes.py)."""
    if verb == "confirm":
        return confirm(factory, fid, person=person, persona=persona, note=note)
    if verb == "close":
        return close(factory, fid, person=person, persona=persona, note=note)
    if verb == "reopen":
        return reopen(factory, fid, person=person, persona=persona, note=note)
    raise LoopRefused(f"say confirm, close or reopen, not {verb!r}")


def waiting(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The fixed items a person has not confirmed yet, live here first (then on disk, then not running here)."""
    order = {True: 0, "on disk": 1, False: 2, None: 3}
    fixed = [r for r in rows if r["state"] == "fixed"]
    return sorted(fixed, key=lambda r: order.get(r.get("live"), 3))


__all__ = ["CLOSABLE", "CLOSED", "REOPENABLE", "VERBS", "act", "close", "confirm", "reopen", "waiting"]
