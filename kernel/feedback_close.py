"""Several feedback items moved in one signed batch (M-262, FR-FBL2): proportional governance, so closing the ten
received items that are duplicates is one decision, not ten.

``close_many(factory, ids, state=..., person, persona, note|commit)`` applies one move to each item in turn, the same
move its own route makes (kernel/feedback_loop.py update, kernel/feedback_verdict.py), and says which were moved and
which were left as they stand and why (an item already closed, a fixed one asked to close without a fix). The factory's
ledger keeps one ``feedback_batch`` record (who, what, how many) beside each item's own ``feedback_state``.

The batch's states:

- ``closed``: close each received or being-fixed item without a fix, with the reason;
- ``won't fix``: a person decides each will not be fixed, with why;
- ``fixed``: each fixed in the commit named;
- ``confirm``: each fixed item works: closed, its fix confirmed.
"""

from __future__ import annotations

from typing import Any

from kernel import feedback_loop, feedback_verdict
from kernel import incidents as inc
from kernel.feedback_loop import LoopRefused
from kernel.store import Factory

STATES = ("closed", "won't fix", "fixed", "confirm")
MOST = 50


def _ids(ids: Any) -> list[str]:
    if not isinstance(ids, list) or not ids:
        raise LoopRefused("name the items: a list such as [\"FB-0011\", \"FB-0012\"]")
    out = list(dict.fromkeys(str(i).strip().upper() for i in ids if str(i).strip()))
    if len(out) > MOST:
        raise LoopRefused(f"at most {MOST} items in one batch")
    return out


def _one(factory: Factory, fid: str, state: str, *, person: str, persona: str, note: str,
         commit: str) -> dict[str, Any]:
    if state == "closed":
        return feedback_verdict.close(factory, fid, person=person, persona=persona, note=note)
    if state == "confirm":
        return feedback_verdict.confirm(factory, fid, person=person, persona=persona, note=note)
    return feedback_loop.update(factory, fid, state=state, by=person, persona=persona, commit=commit, note=note)


def _whole(state: str, note: str, commit: str) -> None:
    """A batch is one of the states, with why when it closes and the commit when it fixes."""
    if state not in STATES:
        raise LoopRefused(f"a batch is one of {', '.join(STATES)}")
    if state in ("closed", "won't fix") and not str(note or "").strip():
        raise LoopRefused("say why they are closed: it is kept with each item")
    if state == "fixed" and not str(commit or "").strip():
        raise LoopRefused("a fix names its commit")


def close_many(factory: Factory, ids: Any, *, state: str, person: str, persona: str, note: str = "",
               commit: str = "") -> dict[str, Any]:
    """One move on each item, signed once; the items it cannot move are left as they stand, each with why."""
    _whole(state, note, commit)
    feedback_verdict._person(person, persona)
    moved, left = [], []
    for fid in _ids(ids):
        try:
            row = _one(factory, fid, state, person=person.strip(), persona=persona, note=str(note or ""),
                       commit=str(commit or ""))
            moved.append({"id": row["id"], "state": row["state"]})
        except LoopRefused as exc:
            left.append({"id": fid, "why": str(exc)})
    inc.ledger_of(factory, None).log("feedback_batch", {"state": state, "by": person.strip(), "persona": persona,
                                                       "moved": [m["id"] for m in moved],
                                                       "left": [x["id"] for x in left]})
    said = f"{len(moved)} moved to {'closed' if state == 'confirm' else state}"
    if left:
        said += f"; {len(left)} left as they stand: " + "; ".join(f"{x['id']}: {x['why']}" for x in left[:5])
    return {"moved": moved, "left": left, "said": said}


__all__ = ["MOST", "STATES", "close_many"]
