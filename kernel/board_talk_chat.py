"""Ask Rihma, by rule, for the questions a project's work waits on and its latest updates (FR-STA1-AC-16, AC-22).

From the last scan (kernel/work_talk.py), never a model's guess and never a scan run unasked:

- "which questions are waiting?", "which questions wait on me?", "what is waiting on Mira?", "whom do the open
  questions wait on?" and the Finnish "mitä kysymyksiä odottaa?" answer the open questions grouped by whom they wait
  on (the asker's own first), each with its file and line; next steps: Take me there (the Board's questions card),
  nudge the coding agent a question waits on (``nudge_agent``, signed on Confirm), and Scan again when the scan is
  over a day old (``scan_project``);
- "what is the latest update on <project>?", "any updates?" answer the newest updates of its own feed.

No questions log and no feed found is said as not measured, with how to keep one.
"""

from __future__ import annotations

import re
from typing import Any

QUESTIONS = re.compile(r"\b(?:which|what|whose|any|open)\b[^?.!]{0,30}\bquestions?\b[^?.!]{0,30}\b(?:wait\w*|open|"
                       r"pending|blocking|asked)\b|\bquestions? (?:waiting|waits|pending|open)\b|\bwh(?:o|om) do "
                       r"(?:the )?(?:open )?questions wait on\b|\bwhat is waiting on\b|\bmitä kysymyksiä\b|"
                       r"\bkysymykset odottavat\b", re.I)
UPDATES = re.compile(r"\b(?:latest|last|newest|recent|any) (?:status )?updates?\b|\bwhat(?:'s| is) the latest\b"
                     r"[^?.!]{0,30}\bupdate|\bupdates feed\b|\buusimmat päivitykset\b|\bmitä uutta\b(?!\s+taulu)", re.I)
BOARD_WORD = re.compile(r"\b(?:taulu\w*|board)\b", re.I)
ME = re.compile(r"\b(?:on|for) (?:me|myself)\b|\bodottaa minua\b", re.I)
ON = re.compile(r"\b(?:waiting|wait|waits) on ([A-Za-z@][\w.' -]{1,40}?)\s*\??$|\bwhat is waiting on ([A-Za-z@][\w.' -]"
                r"{1,40}?)\s*\??$", re.I)
SHOWN = 8


def _scan_age_s(p: Any, at: Any) -> float | None:
    from kernel.scan_history import _at

    t = _at(at)
    return None if t is None else (p.factory.clock.now() - t).total_seconds()


def _next(factory: Any, p: Any, persona: str, talk: dict[str, Any], at: Any) -> list[Any]:
    """Nudge the agent the first open question waits on, and Scan again when the scan is over a day old."""
    from kernel import assistant_ops
    from kernel.status_chat import scan_proposal
    from kernel.swarm_chat import _tool

    out: list[Any] = []
    agent = next((g for g in talk.get("questions_by_whom") or [] if g["kind"] == "agent"), None)
    if agent:
        q = agent["items"][0]
        out.append(assistant_ops.proposal(factory, "nudge_agent", {
            "project": p.pid, "to": _tool(agent["who"]), "kind": "ask",
            "text": f"A question in {q['path']}:{q.get('line') or 1} waits on you: {q['text']} Answer it there and "
                    "say so in the agent channel."}, persona=persona, project=p,
            summary=f"Nudge {agent['who']} about its open question"))
    age = _scan_age_s(p, at)
    if age is None or age > 86400:
        out.append(scan_proposal(factory, p, persona))
    return out


def _mine(g: dict[str, Any], person: str | None, persona: str) -> bool:
    """Whether a group waits on the asker: their name, or their persona (the role they ask as)."""
    from kernel.work_talk import PERSONA_WORDS

    who = g["who"].lower().lstrip("@").strip()
    clean = str(person or "").strip().lower()
    named = bool(clean) and who in (clean, clean.split(" ")[0])
    norm = who.replace("-", " ").replace("_", " ")
    return named or (g["kind"] == "persona"
                     and PERSONA_WORDS.get(norm, PERSONA_WORDS.get(norm.rstrip("s"))) == persona)


def _groups(talk: dict[str, Any], who: str | None, me: bool, person: str | None, persona: str) -> list[dict[str, Any]]:
    rows = list(talk.get("questions_by_whom") or [])
    if me:
        return [g for g in rows if _mine(g, person, persona)]
    if who:
        low = who.lower().lstrip("@")
        rows = [g for g in rows if low in g["who"].lower().lstrip("@")]
    return rows


def _q_lines(title: str, talk: dict[str, Any], scan_id: Any, rows: list[dict[str, Any]]) -> list[str]:
    lines = [f"{title}: {talk['open']} open question(s) in its own log, by whom they wait on (from scan {scan_id}):"]
    for g in rows[:6]:
        oldest = f", oldest asked {g['oldest_at']}" if g.get("oldest_at") else ""
        lines.append(f"- {g['who']} ({g['kind']}): {g['open']} open{oldest}")
        lines += [f"    {x['text']} ({x['path']}:{x.get('line') or 1})" for x in g["items"][:3]]
    lines.append("Next: open the Board's Questions waiting card, answer them where they are, or nudge the agent.")
    return lines


def _target(q: str) -> tuple[bool, str | None]:
    me = bool(ME.search(q))
    named = None if me else ON.search(q)
    return me, next((g for g in named.groups() if g), None) if named else None


def _questions(factory: Any, p: Any, persona: str, q: str, b: dict[str, Any], person: str | None) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    talk = b.get("talk") or {}
    route = f"#/p/{p.pid}/board"
    scan = b.get("scan") or {}
    if not talk.get("measured"):
        return _out(f"{_title(p)}: no questions log or updates feed found in its folders, so whom work waits on is "
                    f"not measured (never 0). How: {talk.get('how') or ''}.", route, "board_questions_open",
                    _next(factory, p, persona, talk, scan.get("at")))
    me, who = _target(q)
    rows = _groups(talk, who, me, person, persona)
    if (me or who) and not rows:
        whom = f"you ({person or persona.replace('_', ' ')})" if me else who
        by_whom = ", ".join(f"{g['who']} {g['open']}" for g in talk["questions_by_whom"][:6])
        return _out(f"No open question in {_title(p)}'s own log waits on {whom}; {talk['open']} open in all, "
                    f"by whom: {by_whom}.", route, "board_questions_open")
    lines = _q_lines(_title(p), talk, scan.get("id"), rows)
    return _out("\n".join(lines), route, "board_questions_open", _next(factory, p, persona, talk, scan.get("at")))


def _updates(factory: Any, p: Any, persona: str, b: dict[str, Any]) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    talk = b.get("talk") or {}
    ups = talk.get("updates") or []
    route = f"#/p/{p.pid}/board"
    if not ups:
        return _out(f"{_title(p)} keeps no updates feed Rihmasto found (not measured, never 0). How: "
                    f"{talk.get('how') or 'keep dated updates in UPDATES.md'}.", route, "board_updates_open",
                    _next(factory, p, persona, {}, (b.get("scan") or {}).get("at")))
    lines = [f"{_title(p)}'s latest updates, newest first:"]
    lines += [f"- {u.get('at') or 'undated'}{' ' + u['by'] if u.get('by') else ''}: {u['text']} "
              f"({u['path']}:{u.get('line') or 1})" for u in ups[:SHOWN]]
    return _out("\n".join(lines), route, "board_updates_open", _next(factory, p, persona, {}, (b.get("scan") or {})
                                                                     .get("at")))


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None) -> dict[str, Any] | None:
    """The questions or updates answer, or None when the question is not about them."""
    from kernel import organic_board
    from kernel.status_chat import _out, _project, scan_proposal

    q = " ".join(str(question or "").split())
    asks_q = QUESTIONS.search(q)
    asks_u = None if BOARD_WORD.search(q) else UPDATES.search(q)
    if not (asks_q or asks_u) or re.search(r"\b(?:decision|decide|approv|rihmasto'?s? (?:own )?question)", q, re.I):
        return None
    p = _project(factory, project, q)
    if p is None:
        return None
    b = organic_board.board(p)
    if not b.get("scanned"):
        return _out(f"{p.meta.get('title') or p.pid} was never scanned, so its questions log and updates are not "
                    "read yet. Scan it: I read its folders where they are and put them on the Board.",
                    f"#/p/{p.pid}/board", "project_scan", [scan_proposal(factory, p, persona)])
    return _questions(factory, p, persona, q, b, person) if asks_q else _updates(factory, p, persona, b)


__all__ = ["QUESTIONS", "UPDATES", "answer"]
