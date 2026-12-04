"""Ask Rihma marks a collected signal in the person's words (FR-SGA1), from the records, never by guess.

- "SS-1:r2 was told: replied in the issue", "I told the reporter of tryit:C-0004": ``mark_signal_told``;
- "reopen SS-1:r1: the boat still sinks when loaded": ``reopen_signal`` (only a fixed or closed signal, with what
  still happens);
- "SS-1:r3 is not noise: it is a real bug", "SS-1:r3 is not noise after all": ``unmark_signal``.

Each is proposed for the person's signed confirmation on the same route as the Square's drawer buttons, or refused
with why from the record ("SS-1:r3 is still open: nothing to reopen"). A question ("was SS-1:r2 told?") is answered
with the loop's Told step and proposes nothing.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "mark_signal_told": ("Mark that the person who reported a signal was told", "POST",
                         "/api/projects/{pid}/signals/told", ("signal", "how"), ("signal", "how"), "signal_told"),
    "reopen_signal": ("Reopen a fixed signal: it still happens", "POST", "/api/projects/{pid}/signals/reopen",
                      ("signal", "why"), ("signal", "why"), "signal_reopen"),
    "unmark_signal": ("A signal marked noise is not noise after all", "POST", "/api/projects/{pid}/signals/unmark",
                      ("signal", "why"), ("signal", "why"), "signal_unmark"),
}
REF = re.compile(r"\b(SS-\d{1,5}:[\w.#/-]{1,120}?|tryit:C-\d{1,6})(?=[\s:;,!?)]|\.?$|\.\s)")
TOLD = re.compile(r"\b(was|were|has been|have been|got|is|are) (told|informed|notified|answered|replied to)\b|"
                  r"\b(i|we) (told|informed|notified|answered|replied to)\b|\bmark\w* (it |this |\S+ )?(as )?told\b|"
                  r"^\W*(was|were|has|have|did)\b.{0,160}\b(told|informed|notified)\b", re.I)
REOPEN = re.compile(r"\breopen\b", re.I)
UNMARK = re.compile(r"\b(is|was) (not|no longer) noise\b|\bnot noise after all\b|\bunmark\b", re.I)
ASKED = re.compile(r"^\W*(was|were|has|have|did|is|are|who|whether|tell me if)\b|\?\W*$", re.I)
WORDS = (re.compile(r"[:–—]\s*(?P<w>.{3,})$", re.S), re.compile(r"\s-\s(?P<w>.{3,})$", re.S),
         re.compile(r"(?P<w>\b(?:by|via|because|since|over|on the)\s+.{3,})$", re.S))


def _words(q: str, end: int) -> str:
    """The person's own words after the ref: after a colon or a dash, or from "by", "via", "because" on."""
    tail = q[end:]
    for pat in WORDS:
        got = pat.search(tail)
        if got:
            return " ".join(got.group("w").split()).rstrip(".")[:200]
    return ""


def _find(factory: Any, project: Any, question: str, ref: str) -> tuple[Any, dict[str, Any] | None]:
    """The project the signal is on (named, open, else any product that has it) and its record as its source says
    it."""
    from kernel import signal_themes as st
    from kernel import signal_view as sv

    here = _here(factory, project, question)
    for p in ([here] if here is not None else []) + [p for p in sv.products(factory) if here is None
                                                     or p.pid != here.pid]:
        rec = next((r for r in st.records(p, with_noise=True, marked=False) if r["ref"] == ref), None)
        if rec is not None:
            return p, rec
    return here, None


def _route(p: Any, ref: str) -> str:
    return f"#/square?project={p.pid}&trace={ref}"


def _propose(factory: Any, p: Any, op: str, args: dict[str, Any], persona: str, summary: str, said: str,
             control: str) -> dict[str, Any]:
    from kernel import assistant_ops

    got = assistant_ops.proposal(factory, op, args | {"project": p.pid}, persona=persona, project=p, summary=summary)
    return _out(said + (" Confirm below; it is signed with your name and kept in the project's ledger." if got
                        else ""), _route(p, args["signal"]), control, [got] if got else [], p.pid)


def _told(factory: Any, p: Any, rec: dict[str, Any], q: str, end: int, persona: str) -> dict[str, Any]:
    from kernel import signal_marks

    ref = rec["ref"]
    mark = signal_marks.store(p)["told"].get(ref)
    step = signal_marks.told_step(p, rec | ({"told": mark} if mark else {}))
    if ASKED.search(q) or mark:
        more = "" if mark else " Say \"" + ref + " was told: <how>\" and I record who told them and how."
        return _out(f"{ref}: {step['said']}.{more}", _route(p, ref), "signal_told", [], p.pid)
    how = _words(q, end) or "said so in Ask Rihma"
    return _propose(factory, p, "mark_signal_told", {"signal": ref, "how": how}, persona, f"{ref}: told ({how})",
                    f"I record that the person who reported {ref} (\"{rec['text'][:80]}\") was told: {how}.",
                    "signal_told")


def _reopen(factory: Any, p: Any, rec: dict[str, Any], q: str, end: int, persona: str) -> dict[str, Any]:
    from kernel import signal_marks

    ref = rec["ref"]
    if rec.get("status") not in signal_marks.DONE:
        state = "still open" if rec.get("status") == "open" else "without a status from its source"
        return _out(f"{ref} is {state}: nothing to reopen.", _route(p, ref), "signal_reopen", [], p.pid)
    held = signal_marks.store(p)["reopened"].get(ref)
    if held and signal_marks._holds(held, rec):
        return _out(f"{ref} was reopened already by {held['by']}: {held['why']}.", _route(p, ref), "signal_reopen",
                    [], p.pid)
    why = _words(q, end)
    if not why:
        return _out(f"{ref} reads {rec['status']}. Say what still happens: \"reopen {ref}: <what you see>\"; the "
                    "reopen is kept with your name.", _route(p, ref), "signal_reopen", [], p.pid)
    return _propose(factory, p, "reopen_signal", {"signal": ref, "why": why}, persona, f"Reopen {ref}",
                    f"{ref} reads {rec['status']}; I reopen it: it counts as open again until a newer fix is named. "
                    f"Why: {why}.", "signal_reopen")


def _unmark(factory: Any, p: Any, rec: dict[str, Any], q: str, end: int, persona: str) -> dict[str, Any]:
    from kernel import signal_themes as st

    ref = rec["ref"]
    old = st.store(p)["noise"].get(ref)
    if old is None:
        return _out(f"{ref} is not marked noise: it counts already.", _route(p, ref), "signal_unmark", [], p.pid)
    why = _words(q, end) or "not noise after all, said in Ask Rihma"
    return _propose(factory, p, "unmark_signal", {"signal": ref, "why": why}, persona, f"{ref}: not noise",
                    f"{ref} was marked noise by {old['by']} ({old['why']}); it counts again, and the old mark stays "
                    "in the ledger.", "signal_unmark")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A mark on a collected signal proposed in the person's words, or None when the question is not one."""
    q = str(question or "")
    m = REF.search(q)
    if m is None:
        return None
    act = (_unmark if UNMARK.search(q) else _reopen if REOPEN.search(q) else _told if TOLD.search(q) else None)
    if act is None:
        return None
    ref = m.group(1).rstrip(".")
    p, rec = _find(factory, project, q, ref)
    if p is None or rec is None:
        return _out(f"I find no collected signal {ref}: connect the source it is in first (\"where do my users tell "
                    "me things?\").", "#/square", "signal_trace", [], None)
    return act(factory, p, rec, q, m.end(), persona)


__all__ = ["OPS", "answer"]
