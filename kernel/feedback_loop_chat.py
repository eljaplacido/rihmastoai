"""Ask Rihma and the feedback loop (FR-FBL1): "feedback: ..." is recorded on your confirmation; "what happened to my
feedback?" says, item by item, whether it was taken, fixed (and in which commit) and is running here."""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "report_feedback": ("Record your feedback for Rihmasto", "POST", "/api/feedback/loop", ("words",),
                        ("words", "project"), "fb_loop"),
}
_REPORT = re.compile(r"^\W*(feedback|bug|report|palaute)\s*[:\-]\s*(?P<words>.{6,})$|"
                     r"^\W*(this|that|it) (is|was) (broken|wrong|useless|confusing|not (helpful|working|informative))"
                     r"\b(?P<rest>.*)$", re.I | re.S)
_STATUS = re.compile(r"\b(what (happened|has happened) (to|with)|status of|where is|is anyone (fixing|working on)|"
                     r"did (you|anyone|rihma\w*) fix)\b.{0,30}\b(my )?(feedback|reports?|bugs?|issues?)\b|"
                     r"\bmy feedback\b|\bfeedback loop\b|"
                     r"\bare (my )?(problems|issues) (ever )?(addressed|fixed)\b", re.I)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict | None:
    q = str(question or "").strip()
    if _STATUS.search(q):
        return _status(factory)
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


def _status(factory: Any) -> dict:
    from kernel import feedback_loop

    rows = feedback_loop.items(factory)
    if not rows:
        return _out("Nothing reported yet. Say \"feedback: <what is wrong or missing>\" and it is tracked until it is "
                    "fixed and running here.")
    c = feedback_loop.counts(factory)
    head = (f"{len(rows)} reported: {c['received']} received, {c['being fixed']} being fixed, {c['fixed']} fixed "
            f"({c['live']} running here), {c[feedback_loop.STATES[3]]} won't fix.")
    return _out(head + "\n" + "\n".join("- " + feedback_loop.said(r) for r in rows[:12]))


def _out(text: str, propose: list | None = None) -> dict:
    return {"answer": text, "navigate": {"route": "#/feedback", "control": "fb_loop"}, "propose": propose or [],
            "dropped": [], "sources": [], "by": "map", "matches": ["fb_loop"]}


__all__ = ["OPS", "answer"]
