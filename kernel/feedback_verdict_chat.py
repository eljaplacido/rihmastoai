"""Ask Rihma and a person's verdict on feedback (M-105, FR-FBL2): "FB-0012 works", "reopen FB-0012: still empty", "close
FB-0012, duplicate" and "which feedback waits for my confirmation?".

Each move is proposed, and the person confirms it, signed, on the item's own route (POST /api/feedback/loop/{id} with
state confirm, close or reopen; kernel/feedback_verdict.py). A question is never a move, nor is a denial. "confirm
FB-n" on a fix read from a commit message stays kernel/feedback_loop_chat.py's (the commit is pinned as the fix); on a
fix a person marked it closes the item as working. kernel/feedback_loop_chat.py calls ``answer`` first.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import feedback_verdict

OPS = {
    "confirm_feedback": ("It works: close a fixed item, its fix confirmed by you", "POST",
                         "/api/feedback/loop/{feedback}", ("feedback", "state"), ("state", "note"), "fbl_works"),
    "close_feedback": ("Close a received or being-fixed item without a fix, with why", "POST",
                       "/api/feedback/loop/{feedback}", ("feedback", "state", "note"), ("state", "note"), "fbl_close"),
    "reopen_closed_feedback": ("Reopen a closed or won't-fix item, back to received, with what still happens", "POST",
                               "/api/feedback/loop/{feedback}", ("feedback", "state", "note"), ("state", "note"),
                               "fbl_reopen_closed"),
}
_FID = re.compile(r"\bFB-(\d{1,6})\b", re.I)
_WAITING = re.compile(r"\b(wait\w*|need\w*|left)\b.{0,40}\bconfirm\w*\b|\bunconfirmed\b|\bnot confirmed\b|"
                      r"\bconfirm\w* (?:what|which)\b", re.I)
_FEEDBACK = re.compile(r"\b(feedback|fix(es)?|FB-?)\b", re.I)
_WORKS = re.compile(r"\b(it )?works\b|\bworking now\b|\bit is fine now\b", re.I)
_CONFIRM = re.compile(r"\bconfirm\w*\b", re.I)
_REOPEN = re.compile(r"\b(reopen|re-open|open again)\w*\b", re.I)
_CLOSE = re.compile(r"\bclose\b", re.I)
_WHY = re.compile(r"(?::|,|\bbecause\b|\bsince\b|\bas\b|\s[-–—]\s)\s*(?P<why>.{3,})$", re.S)
SHOWN = 8


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None) -> dict | None:
    q = str(question or "").strip()
    why = _WHY.search(_FID.sub(lambda m: "FB_" + m.group(1), q))      # the reason: after the item's id
    head = q[:why.start()] if why else q
    ids = _FID.findall(head)
    if len(ids) != 1:               # none: the list waiting; several: a batch (kernel/feedback_close_chat.py)
        return _waiting(factory, persona) if not ids and _WAITING.search(q) and _FEEDBACK.search(q) else None
    from kernel.feedback_loop_chat import _NEGATED, _QUESTION

    if _QUESTION.search(head) or _NEGATED.search(head):
        return None
    key = f"FB-{int(ids[0]):04d}"
    if _REOPEN.search(head):
        return _reopen(factory, key, why.group("why").strip() if why else "", persona)
    if _WORKS.search(q) or _CONFIRM.search(head):
        return _confirm(factory, key, persona, explicit=bool(_WORKS.search(q)))
    if _CLOSE.search(head) and why:
        return _close(factory, key, why.group("why").strip(), persona)
    return None


def _row(factory: Any, fid: str) -> dict[str, Any] | None:
    from kernel import feedback_loop

    return next((r for r in feedback_loop.items(factory) if str(r.get("id")).upper() == fid), None)


def _confirm(factory: Any, fid: str, persona: str, *, explicit: bool) -> dict | None:
    row = _row(factory, fid)
    if row is None:
        return _out(f"There is no feedback {fid}: say \"what happened to my feedback?\" for the list.")
    fix = row.get("fix") or {}
    if row["state"] == "fixed" and fix.get("confirmed") is False and not explicit:
        return None                 # "confirm FB-n" on a commit's fix pins the commit (kernel/feedback_loop_chat.py)
    if row["state"] != "fixed":
        return _out(f"{fid} is {row['state']}: only a fixed item is confirmed working. "
                    + ("Say \"reopen " + fid + ": <what still happens>\" if it is not right."
                       if row["state"] in feedback_verdict.REOPENABLE else
                       "Say \"" + fid + " is fixed in <commit>\" once it is fixed."))
    said = (f"{fid} works: it is closed, its fix ({str(fix.get('commit') or '')[:7]}: {fix.get('summary') or 'fixed'}) "
            "confirmed by you.")
    return _proposed(factory, "confirm_feedback", {"feedback": fid, "state": "confirm"}, persona, said)


def _close(factory: Any, fid: str, why: str, persona: str) -> dict:
    row = _row(factory, fid)
    if row is None:
        return _out(f"There is no feedback {fid}: say \"what happened to my feedback?\" for the list.")
    if row["state"] == "fixed":
        return _out(f"{fid} is fixed: say \"{fid} works\" to close it as working, or \"reopen {fid}: <what still "
                    "happens>\".")
    if row["state"] not in feedback_verdict.CLOSABLE:
        return _out(f"{fid} is {row['state']} already: nothing to close.")
    return _proposed(factory, "close_feedback", {"feedback": fid, "state": "close", "note": why[:600]}, persona,
                     f"{fid} is closed without a fix, with your reason: {why[:200]}.")


def _reopen(factory: Any, fid: str, why: str, persona: str) -> dict:
    row = _row(factory, fid)
    if row is None:
        return _out(f"There is no feedback {fid}: say \"what happened to my feedback?\" for the list.")
    if row["state"] not in feedback_verdict.REOPENABLE:
        return _out(f"{fid} is {row['state']}: it is open already.")
    if not why:
        return _out(f"Say what still happens: \"reopen {fid}: <what you still see>\". It goes back to received with "
                    "your note.")
    return _proposed(factory, "reopen_closed_feedback", {"feedback": fid, "state": "reopen", "note": why[:600]},
                     persona, f"{fid} goes back to received, with your note: {why[:200]}. Its earlier fix is kept "
                              "beside it and no longer read from its old commit.")


def _waiting(factory: Any, persona: str) -> dict:
    """The fixed items no person confirmed yet, live here first, each with its proposed confirm."""
    from kernel import assistant_ops, feedback_loop

    rows = feedback_verdict.waiting(feedback_loop.items(factory))
    if not rows:
        return _out("Nothing waits for your confirmation: no feedback reads fixed without a person's word. Say "
                    "\"what happened to my feedback?\" for the whole list.")
    lines = [f"- {feedback_loop.said(r)}" for r in rows[:SHOWN]]
    props = [p for p in (assistant_ops.proposal(factory, "confirm_feedback", {"feedback": r["id"], "state": "confirm"},
                                                persona=persona, project=None, summary=f"{r['id']}: it works")
                         for r in rows[:SHOWN] if r.get("live") is True) if p]
    tail = ("\nConfirm below the ones that work here; one that does not: \"reopen FB-n: <what still happens>\"."
            if props else "\nNone runs here yet: restart the cockpit, or check them where they run, then say "
                          "\"FB-n works\".")
    more = f"\n({len(rows) - SHOWN} more on Your feedback.)" if len(rows) > SHOWN else ""
    return _out(f"{len(rows)} fixed and waiting for your confirmation, live here first:\n" + "\n".join(lines) + more
                + tail, propose=props)


def _proposed(factory: Any, op: str, args: dict[str, Any], persona: str, said: str) -> dict:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, op, args, persona=persona, project=None,
                               summary=f"{args['feedback']}: {args['state']}")
    return _out(said + " Signed in your name and in the factory's ledger. Confirm below.", propose=[p] if p else [])


def _out(text: str, propose: list | None = None) -> dict:
    return {"answer": text, "navigate": {"route": "#/feedback", "control": "fb_loop"}, "propose": propose or [],
            "dropped": [], "sources": [], "by": "rule", "matches": ["fb_loop"]}


__all__ = ["OPS", "answer"]
