"""Ask Rihma moves several feedback items in one signed batch (M-262, FR-FBL2), and says the next step from the list.

- "confirm the fixed ones": every fixed item that runs here, closed as working, one proposal;
- "close the received ones that mention the map: duplicates": the received items whose words name it (at most ten),
  closed with the reason, one proposal, and which stay open;
- "close FB-0011, FB-0012 and FB-0013: duplicates" / "won't fix FB-0011 and FB-0012: out of scope": those items;
- ``next_step(rows)``: the line "what happened to my feedback?" ends with, from the real counts.

Every batch goes to POST /api/feedback/loop/batch (kernel/feedback_close.py close_many), signed by the person who
confirms it; each item's move is in the factory's ledger with one record for the batch. kernel/feedback_loop_chat.py
calls ``answer`` after kernel/feedback_verdict_chat.py.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "batch_feedback": ("Move several feedback items in one signed batch: closed, won't fix, fixed or confirmed",
                       "POST", "/api/feedback/loop/batch", ("ids", "state"), ("ids", "state", "note", "commit"),
                       "fbl_batch"),
}
SHOWN = 10
_FIDS = re.compile(r"\bFB-(\d{1,6})\b", re.I)
_CONFIRM_ALL = re.compile(r"\bconfirm\b.{0,20}\b(all|every|the)\b.{0,20}\bfix(ed|es)\b", re.I)
_CLOSE_SOME = re.compile(r"\bclose\b.{0,30}\b(received|open|new)\b(?: (?:ones|items|feedback))?"
                         r"(?:\s+(?:that|which|about|on|mentioning|naming)\s+(?P<about>[^:]+?))?\s*(?::|\bbecause\b|"
                         r"\s[-–—]\s)\s*(?P<why>.{3,})$", re.I | re.S)
_MANY = re.compile(r"^\W*(?P<verb>close|won'?t fix)\b(?P<ids>[^:]*?)(?::|\bbecause\b|\s[-–—]\s)\s*(?P<why>.{3,})$",
                   re.I | re.S)
_STOP = {"the", "a", "an", "that", "which", "about", "mention", "mentions", "mentioning", "say", "says", "on", "of",
         "ones", "items", "it", "its", "is", "are"}


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None) -> dict | None:
    q = str(question or "").strip()
    if _CONFIRM_ALL.search(q):
        return _confirm_all(factory, persona)
    some = _CLOSE_SOME.search(q)
    if some and not _FIDS.search(q[:some.start("why")]):
        return _close_some(factory, some.group("about") or "", some.group("why").strip(), persona)
    many = _MANY.match(q)
    ids = [f"FB-{int(n):04d}" for n in _FIDS.findall(many.group("ids"))] if many else []
    if many and len(ids) > 1:
        state = "closed" if many.group("verb").lower() == "close" else "won't fix"
        return _batch(factory, ids, state, many.group("why").strip(), persona,
                      f"{', '.join(ids)} read {state}, with your reason.")
    return None


def _rows(factory: Any) -> list[dict[str, Any]]:
    from kernel import feedback_loop

    return feedback_loop.items(factory)


def _confirm_all(factory: Any, persona: str) -> dict:
    rows = [r for r in _rows(factory) if r["state"] == "fixed"]
    here = [r for r in rows if r.get("live") is True]
    if not here:
        return _out(f"{len(rows)} read fixed, none running here yet: confirm a fix where it runs, then say \"FB-n "
                    "works\"." if rows else "Nothing reads fixed: nothing to confirm.")
    ids = [r["id"] for r in here[:SHOWN]]
    left = len(rows) - len(ids)
    said = (f"{len(ids)} fixed and running here close as working, each fix confirmed by you: {', '.join(ids)}."
            + (f" {left} more stay fixed (not running here yet, or past the first {SHOWN})." if left else ""))
    return _batch(factory, ids, "confirm", "", persona, said)


def _words(about: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9äöå]{3,}", about.lower()) if w not in _STOP]


def _close_some(factory: Any, about: str, why: str, persona: str) -> dict:
    open_rows = [r for r in _rows(factory) if r["state"] == "received"]
    words = _words(about)
    hit = [r for r in open_rows if all(w in str(r.get("words") or "").lower() for w in words)]
    if not hit:
        return _out(f"No received item {'names ' + ' '.join(words) if words else 'is open'}: nothing to close. "
                    f"{len(open_rows)} received in all.")
    ids = [r["id"] for r in hit[:SHOWN]]
    stay = [r["id"] for r in open_rows if r["id"] not in ids]
    said = (f"{len(ids)} received item{'s close' if len(ids) != 1 else ' closes'} without a fix, with your reason: "
            f"{', '.join(ids)}." + (f" Still open: {', '.join(stay[:SHOWN])}" + ("…" if len(stay) > SHOWN else "") + "."
                                     if stay else " Nothing else is received."))
    return _batch(factory, ids, "closed", why, persona, said)


def _batch(factory: Any, ids: list[str], state: str, why: str, persona: str, said: str) -> dict:
    from kernel import assistant_ops

    args = {"ids": ids, "state": state} | ({"note": why[:600]} if why else {})
    p = assistant_ops.proposal(factory, "batch_feedback", args, persona=persona, project=None,
                               summary=f"{len(ids)} feedback items: {state}")
    return _out(said + " One signature for the batch; each item's move is in the factory's ledger. Confirm below.",
                propose=[p] if p else [])


def next_step(rows: list[dict[str, Any]]) -> str:
    """What to do next, from the list as it stands: confirm what runs here, take or close what is received."""
    fixed = [r for r in rows if r["state"] == "fixed"]
    here = [r for r in fixed if r.get("live") is True]
    received = [r for r in rows if r["state"] == "received"]
    if here:
        return (f"Next: {len(here)} fixed and running here wait for your word: say \"{here[0]['id']} works\" or "
                "\"confirm the fixed ones\", or \"reopen FB-n: <what still happens>\".")
    if received:
        return (f"Next: {len(received)} received: say \"take {received[0]['id']}\", or close the ones you do not need "
                "on Your feedback (Select, then Close selected) or \"close the received ones that <words>: <why>\".")
    if fixed:
        return "Next: the fixes are not running here yet: restart the cockpit, then confirm them."
    return "Next: nothing waits on you. Say \"feedback: <what is wrong>\" when something is."


def _out(text: str, propose: list | None = None) -> dict:
    return {"answer": text, "navigate": {"route": "#/feedback", "control": "fbl_batch"}, "propose": propose or [],
            "dropped": [], "sources": [], "by": "rule", "matches": ["fbl_batch", "fb_loop"]}


__all__ = ["OPS", "answer", "next_step"]
