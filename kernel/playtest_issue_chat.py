"""Ask Rihma to report an issue found in play, by rule (FR-INS2-AC-10; kernel/playtest_issue.py), called by
kernel/insights_chat.py before a play-test record.

"report an issue in the ford: wolves run away", "report a bug with the harbour: the boats sink", "report a play-test
issue: the menu freezes" (the whole build), "the ford is broken: the gate never opens" (a part the map names): the issue
proposed as ``report_playtest_issue`` {subsystem, text}, signed when the person confirms; the developer gets it as a
card and the map's row lists it. A part the map does not have is said, with its parts; nothing is proposed then.

Only for a persona who records play-tests (insights_playtest.RECORDERS) in a project with a play-test map; the whole
build ("report an issue: ...", no part named) only in a game or with a play word ("play-test", "from play"). Otherwise
None, so a generic "report an issue: ..." stays Report a change (kernel/ask_do_verbs.py FILE_CHANGE).
"""

from __future__ import annotations

import re
from typing import Any

REPORT = re.compile(r"\breport (?:an? )?(?:play-?test )?(?:issue|bug|problem) (?:in|with|on|about) (?:the )?"
                    r"(?P<part>[\w -]{2,40}?)\s*[:,;-]\s*(?P<text>.+)", re.I)
WHOLE = re.compile(r"^\W*report(?: an? (?:play-?test )?(?:issue|bug|problem))?(?: (?:found )?(?:in|from) play)?\s*:"
                   r"\s*(?P<text>.+)", re.I)
PLAY = re.compile(r"\bplay-?test|\b(?:in|from) play\b", re.I)
BROKEN = re.compile(r"^\W*(?:the )?(?P<part>[\w -]{2,40}?) (?:is broken|broke|is buggy|does ?n[o']t work)\s*[:,;-]\s*"
                    r"(?P<text>.+)", re.I)


def _part(project: Any, said: str) -> str | None:
    from kernel.insights_playtest import view

    keys = {r["key"]: r for r in view(project)["rows"]}
    key = said.strip().lower().replace(" ", "_")
    if key in keys:
        return key
    low = said.strip().lower()
    if low in ("game", "build", "whole game", "whole build", "app", "whole app"):
        return "*"
    return next((k for k, r in keys.items() if k.replace("_", " ") == low or str(r.get("label") or "").lower() == low),
                None)


def found(question: str) -> tuple[str | None, str] | None:
    """(the part said, or None for the whole build; the text) when the words report an issue, else None."""
    q = str(question or "")
    for rx in (REPORT, BROKEN):
        m = rx.search(q)
        if m:
            return m.group("part"), m.group("text").strip()
    m = WHOLE.search(q)
    return (None, m.group("text").strip()) if m else None


def _map(project: Any, persona: str, said: str | None, question: str) -> dict[str, Any] | None:
    """The play-test map when this rule may take the words here: a persona who records play-tests, a project with a
    map, and for the whole build a game or a play word; else None (Report a change takes a generic report)."""
    from kernel.insights_playtest import RECORDERS, view

    if project is None or persona not in RECORDERS:
        return None
    v = view(project)
    if not (v["game"] or v["rows"]) or (said is None and not v["game"] and not PLAY.search(question)):
        return None
    return v


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The issue proposed as report_playtest_issue, or None when the words do not report one here."""
    from kernel import assistant_ops
    from kernel.insights_chat import _out

    got = found(question)
    if got is None:
        return None
    said, text = got
    v = _map(project, persona, said, question)
    if v is None:
        return None
    sub = "*" if said is None else _part(project, said)
    route = f"#/p/{project.pid}/insights?lens=end_user"
    if sub is None:
        if not REPORT.search(question):     # "the X is broken" about something not on the map is not this rule's
            return None
        parts = ", ".join(r["key"] for r in v["rows"][:10]) or "none mapped yet"
        return _out(f"The play-test map has no part {said!r}. Its parts: {parts}. Say which, or \"report a play-test "
                    "issue: ...\" for the whole build.", route, [], project.pid)
    where = "the whole build" if sub == "*" else sub
    p = assistant_ops.proposal(factory, "report_playtest_issue", {"subsystem": sub, "text": text[:2000]},
                               persona=persona, project=project, summary=f"Report a play-test issue in {where}")
    out = _out(f"I can file it for the developer: a play-test issue in {where}: \"{text[:200]}\". Confirm and the "
               "developer gets it as a card; it shows on the map's row, signed with your name.", route,
               [p] if p else [], project.pid)
    return out | {"navigate": {"route": route, "control": "playtest_report"}}


__all__ = ["answer", "found"]
