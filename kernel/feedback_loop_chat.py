"""Ask Rihma and the feedback loop (FR-FBL1): "feedback: ..." is recorded on your confirmation; "what happened to my
feedback?" says, item by item, whether it was taken, fixed (and in which commit) and is running here.

"What happened to my report?" without an id answers from the person's own reports on the Square first (each with
its state and Take me there), with one line for their feedback about Rihmasto itself; a question that names Rihmasto
answers Rihmasto's own feedback, as before, and so do "what happened to my feedback?" and any question asked on Your
feedback. A person moves an item on in their own words, as a coding agent does over MCP: "I'll take FB-0016",
"FB-0016 is fixed in abc1234", "confirm FB-0016" (a fix read from a commit message), "won't fix FB-0001: <why>"; each
is proposed and the person confirms it, signed, on the item's own route. A question ("can you confirm FB-0016 is
fixed?") is never a move, nor is a negation, but one: "FB-0016 is not fixed: <what still happens>" moves a fixed item
back to being fixed with that note (``reopen_feedback``, FR-FBX1), as Not fixed on Your feedback does.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import feedback_loop  # at the module's top: the commit this process started on is read at its start

OPS = {
    "report_feedback": ("Record your feedback for Rihmasto", "POST", "/api/feedback/loop", ("words",),
                        ("words", "project"), "fb_loop"),
    "update_feedback": ("Move your feedback on: take it, fix it, confirm it or won't fix", "POST",
                        "/api/feedback/loop/{feedback}", ("feedback", "state"), ("state", "commit", "summary", "note"),
                        "fb_loop"),
    "reopen_feedback": ("Not fixed: move a fixed item back to being fixed, with what still happens", "POST",
                        "/api/feedback/loop/{feedback}", ("feedback", "state", "note"), ("state", "note"),
                        "fbl_reopen"),   # FR-FBX1
}
OPS.update(__import__("kernel.feedback_verdict_chat", fromlist=["OPS"]).OPS)   # confirm, close, reopen (FR-FBL2)
OPS.update(__import__("kernel.feedback_close_chat", fromlist=["OPS"]).OPS)   # several in one signed batch (FR-FBL2)
_REPORT = re.compile(r"^\W*(feedback|bug|report|palaute)\s*[:\-]\s*(?P<words>.{6,})$|"
                     r"^\W*(this|that|it) (is|was) (broken|wrong|useless|confusing|not (helpful|working|informative))"
                     r"\b(?P<rest>.*)$", re.I | re.S)
_STATUS = re.compile(r"\b(what (happened|has happened) (to|with)|status of|where is|is anyone (fixing|working on)|"
                     r"did (you|anyone|rihma\w*) fix)\b.{0,30}\b(my )?(feedback|reports?|bugs?|issues?)\b|"
                     r"\bmy feedback\b|\bfeedback loop\b|"
                     r"\bare (my )?(problems|issues) (ever )?(addressed|fixed)\b", re.I)
_ABOUT_RIHMA = re.compile(r"\b(rihma\w*|this cockpit)\b", re.I)
_FID = re.compile(r"\bFB-(\d{1,6})\b", re.I)
# A question about an item, or a move denied, is never a move: "FB-0002 fixed?", "can you confirm FB-0002 is fixed?",
# "tell me whether ...", "FB-0002 is not fixed", "nobody is working on FB-0001".
_QUESTION = re.compile(r"^\W*(is|was|has|have|did|does|do|what|where|why|how|when|who|which|can|could|would|will|"
                       r"are|should|shall|may|might|tell me|check|show)\b|\?\W*$|\b(whether|if)\b", re.I)
_NEGATED = re.compile(r"\b(not|never|no longer|nobody|no one|none|still|cannot|\w+n['’]t|isnt|wasnt|hasnt|havent|"
                      r"arent|doesnt|didnt|dont|cant|aint)\b", re.I)
_SQUARE_WORDS = re.compile(r"\b(reports?|bugs?|issues?|problems?)\b", re.I)
_FEEDBACK_WORDS = re.compile(r"\bfeedback\b", re.I)
_WONT = re.compile(r"\b(won'?t|will not|not going to|do not|don'?t) fix\b", re.I)
_TAKE = re.compile(r"\b(i'?ll take|i take|take(?! me\b)|taking|i'?m (fixing|on)|i'?ll fix|i will fix|working on|"
                   r"start(ing)? on|assign\w* (it )?to me)\b", re.I)
_FIXED = re.compile(r"\bfixed\b|\bconfirm\w*\b|\b(close|resolve)\w*\b", re.I)
_CLOSE = re.compile(r"\b(close|resolve)\w*\b", re.I)
_COMMIT = re.compile(r"\b(?:in|by|with|at|commit)\s+(?:commit\s+)?([0-9a-f]{7,40})\b", re.I)
_WHY = re.compile(r"(?::|\bbecause\b|\bsince\b|\s[-–—]\s)\s*(?P<why>.{3,})$", re.S)
_NOT_FIXED = re.compile(r"\b(?:is|was)\s+(?:still\s+)?not\s+(?:really\s+)?fixed\b|\b(?:isn'?t|wasn'?t)\s+fixed\b|"
                        r"\bnot fixed after all\b|\bis still broken\b", re.I)
SHOWN = 8


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None,
           view: str | None = None) -> dict | None:
    q = str(question or "").strip()
    from kernel import feedback_close_chat, feedback_verdict_chat  # a person's verdict and batches first (FBL2)

    said = (feedback_close_chat.answer(factory, q, project, persona, person)
            or feedback_verdict_chat.answer(factory, q, project, persona, person))
    if said:
        return said
    fid = _FID.search(q)
    if fid and _not_fixed(q):
        return _move_back(factory, q, f"FB-{int(fid.group(1)):04d}", persona)
    if fid and _moves(q):
        return _move(factory, q, f"FB-{int(fid.group(1)):04d}", persona)
    if _STATUS.search(q):
        return _status(factory, q, project, persona, person, view)
    m = _REPORT.match(q)
    if not m:
        return None
    from kernel import assistant_ops

    words = (m.group("words") or q).strip()
    args = {"words": words} | ({"project": project.pid} if project is not None else {})
    p = assistant_ops.proposal(factory, "report_feedback", args, persona=persona, project=project)
    return _out("I record it as feedback for Rihmasto: it is tracked in Your feedback until it is fixed and running "
                "here, and a coding agent working on Rihmasto sees it over MCP (rihma_feedback_open). Confirm "
                "below.", propose=[p] if p else [])


def _moves(q: str) -> bool:
    """Whether the words move an item on: a take, a fix or a won't fix said, not asked and not denied (the reason
    after a colon or "because" is the move's note and is not read for it)."""
    if _REPORT.match(q) or not (_WONT.search(q) or _TAKE.search(q) or _FIXED.search(q)):
        return False
    why = _WHY.search(q)
    head = q[:why.start()] if why else q
    return not _QUESTION.search(head) and not _NEGATED.search(_WONT.sub(" ", head))


def _not_fixed(q: str) -> bool:
    """Whether the words say a fixed item is not fixed (said, not asked; the note after a colon is not read)."""
    why = _WHY.search(q)
    head = q[:why.start()] if why else q
    return bool(_NOT_FIXED.search(head)) and not _QUESTION.search(head)


def _move_back(factory: Any, q: str, fid: str, persona: str) -> dict:
    """A fixed item moved back to being fixed, with what still happens (FR-FBX1); refused for one not fixed."""
    from kernel import assistant_ops

    row = next((r for r in feedback_loop.items(factory) if str(r.get("id")).upper() == fid), None)
    if row is None:
        return _out(f"There is no feedback {fid}: say \"what happened to my feedback?\" for the list.")
    if row["state"] != "fixed":
        return _out(f"{fid} is {row['state']}, not fixed: nothing to move back.")
    why = _WHY.search(_FID.sub(" ", q, count=1))
    if not why:
        return _out(f"Say what still happens: \"{fid} is not fixed: <what you still see>\". The note is kept with "
                    "your name.")
    note, fix = why.group("why").strip()[:600], row.get("fix") or {}
    said = (f"{fid} reads fixed in {str(fix.get('commit') or '')[:7]}"
            + (" (read from its commit message, not confirmed)" if fix.get("confirmed") is False else "")
            + f"; it goes back to being fixed, with your note: {note[:200]}.")
    p = assistant_ops.proposal(factory, "reopen_feedback", {"feedback": fid, "state": "being fixed", "note": note},
                               persona=persona, project=None, summary=f"{fid}: not fixed")
    return _out(said + " Every move is in the factory's ledger. Confirm below.", propose=[p] if p else [])


def _move(factory: Any, q: str, fid: str, persona: str) -> dict:
    """An item moved on in the person's words, proposed for their signed confirmation (the MCP tool's move)."""
    row = next((r for r in feedback_loop.items(factory) if str(r.get("id")).upper() == fid), None)
    if row is None:
        return _out(f"There is no feedback {fid}: say \"what happened to my feedback?\" for the list.")
    why = _WHY.search(_FID.sub(" ", q, count=1))
    note = why.group("why").strip() if why else ""
    named = _COMMIT.search(q)
    if _WONT.search(q):
        if not note:
            return _out(f"Say why {fid} will not be fixed: \"won't fix {fid}: <why>\". Only a person decides it.")
        return _proposed(factory, fid, {"state": "won't fix", "note": note}, persona,
                         f"{fid} reads won't fix, with your reason, in your name.")
    if _TAKE.search(q) and not named:
        return _proposed(factory, fid, {"state": "being fixed"}, persona,
                         f"{fid} reads being fixed by you, so nobody takes it twice.")
    return _closed(factory, q, row, named.group(1) if named else None, note, persona)


def _closed(factory: Any, q: str, row: dict[str, Any], named: str | None, note: str, persona: str) -> dict:
    """Fixed in the commit named (or confirmed in the one a commit message gave), closed with a reason, or the ask
    for one of them."""
    fid, fix = str(row["id"]), row.get("fix") or {}
    commit = named or (fix.get("commit") if row["state"] == "fixed" else None)
    if not commit:
        if _CLOSE.search(q) and note:
            return _proposed(factory, fid, {"state": "won't fix", "note": note}, persona,
                             f"{fid} is closed as won't fix, with your reason, in your name.")
        return _out(f"{fid} is {row['state']}. To close it, say the commit that fixed it (\"{fid} is fixed in "
                    f"<commit>\") or why it will not be fixed (\"won't fix {fid}: <why>\").")
    from_commit = fix.get("confirmed") is False and commit == fix.get("commit")
    args = {"state": "fixed", "commit": commit} | ({"summary": fix["summary"]} if fix.get("summary") else {})
    said = (f"You confirm {fid} fixed in {commit[:7]} ({fix.get('summary') or 'its commit'}), read from its commit "
            "message until now." if from_commit else f"{fid} reads fixed in {commit[:7]}, in your name.")
    return _proposed(factory, fid, args, persona, said)


def _proposed(factory: Any, fid: str, args: dict[str, Any], persona: str, said: str) -> dict:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, "update_feedback", {"feedback": fid} | args, persona=persona, project=None,
                               summary=f"{fid}: {args['state']}")
    return _out(said + " Every move is in the factory's ledger. Confirm below.", propose=[p] if p else [])


def _status(factory: Any, q: str, project: Any, persona: str, person: str | None, view: str | None) -> dict:
    """Where each item stands. A person's reports, bugs or issues are their Square reports first; their feedback, a
    question naming Rihmasto and any question asked on Your feedback are Rihmasto's own list."""
    rows = feedback_loop.items(factory)
    square_first = (view != "feedback" and _SQUARE_WORDS.search(q) and not _FEEDBACK_WORDS.search(q)
                    and not _ABOUT_RIHMA.search(q))
    if person and square_first:
        from kernel import try_chat  # a tester's own Try it reports, each fix's verdict proposed (FR-SGA1)

        tried = try_chat.answer(factory, q, project, persona, person)
        if tried:
            return tried
        mine = _square_reports(factory, project, person)
        if mine:
            return _mine(factory, project, mine, rows, persona, person)
    if not rows:
        return _out("Nothing reported yet. Say \"feedback: <what is wrong or missing>\" and it is tracked until it is "
                    "fixed and running here.")
    from kernel.feedback_close_chat import next_step

    c = feedback_loop.counts(factory)
    head = (f"{len(rows)} reported: {c['received']} received, {c['being fixed']} being fixed, {c['fixed']} fixed "
            f"({c['live']} running here), {c[feedback_loop.STATES[3]]} won't fix, {c['closed']} closed.")
    return _out(head + "\n" + "\n".join("- " + feedback_loop.said(r) for r in rows[:12]) + "\n" + next_step(rows))


def _square_reports(factory: Any, project: Any, person: str) -> list[dict[str, Any]]:
    """The person's own reports on the Square: the needs they raised, and the records collected on the open project
    that they wrote."""
    from kernel import signals

    who = person.strip().lower()
    out = [{"ref": s["id"], "id": s["id"], "text": s.get("text") or "", "state": s.get("state"),
            "route": f"#/square?trace={s['id']}", "pid": None}
           for s in signals.signals(factory) if str(s.get("person") or "").strip().lower() == who]
    if project is not None and not project.pid.startswith("_"):
        from kernel import signal_themes

        out += [{"ref": r["ref"], "id": r.get("id"), "text": r.get("text") or "",
                 "state": r.get("status") or "collected", "pid": project.pid,
                 "route": f"#/square?project={project.pid}&trace={r['ref']}"}
                for r in signal_themes.records(project) if str(r.get("who") or "").strip().lower() == who]
    return out


def _mine(factory: Any, project: Any, mine: list[dict[str, Any]], rows: list[dict[str, Any]], persona: str,
          person: str) -> dict:
    """The person's reports on the Square, each with its state and Take me there; one report traced in full."""
    from kernel import signals_chat

    own = sum(1 for r in rows if str(r.get("person") or "").strip().lower() == person.strip().lower())
    tail = (f"\nAnd {own} report{'s' if own != 1 else ''} about Rihmasto itself: say \"my Rihmasto feedback\"."
            if own else "\nNothing from you about Rihmasto itself: say \"my Rihmasto feedback\" to see that list.")
    if len(mine) == 1:
        one = mine[0]
        got = (signals_chat.held_answer(factory, one["ref"], persona) if one["pid"] is None
               else signals_chat.trace_answer(factory, project, one["ref"], persona))
        there = [x | {"args": {**x["args"], "route": one["route"]}} if x.get("action") == "open" else x
                 for x in got["propose"]]                                  # Take me there: the report's own trace
        return got | {"answer": got["answer"] + tail, "navigate": {**got["navigate"], "route": one["route"]},
                      "propose": there}
    lines = [f"- {r['ref']} \"{r['text'][:80]}\": {signals_chat.HELD_STATE.get(str(r['state']), str(r['state']))}"
             for r in mine[:SHOWN]]
    more = f"\n({len(mine) - SHOWN} more on the Square.)" if len(mine) > SHOWN else ""
    return {"answer": f"Your {len(mine)} reports on the Square:\n" + "\n".join(lines) + more + tail,
            "navigate": {"route": mine[0]["route"], "control": "signal_trace"},
            "propose": [{"action": "open", "args": {"route": r["route"]}, "why": f"Take me there: {r['ref']}",
                         "project": r["pid"]} for r in mine[:SHOWN]],
            "dropped": [], "sources": [], "by": "rule", "matches": ["signal_trace"]}


def _out(text: str, propose: list | None = None) -> dict:
    return {"answer": text, "navigate": {"route": "#/feedback", "control": "fb_loop"}, "propose": propose or [],
            "dropped": [], "sources": [], "by": "map", "matches": ["fb_loop"]}


__all__ = ["OPS", "answer"]
