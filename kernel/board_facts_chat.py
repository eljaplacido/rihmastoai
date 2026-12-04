"""Ask Rihma, by rule, what changed on the Board and what matters most there (FR-STA1-AC-17, AC-19).

Read from the kept scans (kernel/scan_history.py) and the Board (kernel/organic_board.py), with a next step each,
through kernel/ask_state.py's topics:

- "what changed on the board since yesterday?", "what's new on the board this week?" (and in Finnish, "mitä uutta
  taululla", "mitä uutta taululla tällä viikolla"; "mikä muuttui" stays the assessment's): the new, moved and closed
  cards since the baseline, with the next step (open the new cards in progress, or scan now when the last scan is
  over a day old); one scan alone is not measured. "What did the agents do since yesterday?" stays the development
  trace's (kernel/devask.py);
- "what is the highest priority open work?", "which must-haves are open?": the open cards by their own priority
  (kernel/board_rank.py), with the first must-have in progress or without an owner to open;
- "how big is S1-22?": the card's size and priority, and its epic with its stage.
"""

from __future__ import annotations

import re
from typing import Any

SINCE = re.compile(r"\b(?:what(?:'s| is| has)?|anything)\b[^?.!]{0,20}\b(?:changed|new|moved|happened)\b[^?.!]{0,25}"
                   r"\bboard\b|\bboard\b[^?.!]{0,30}\b(?:since yesterday|this week|changed)\b|\btaulu\w*\b[^?.!]{0,30}"
                   r"\b(?:muuttui|uutta|eilen|viikolla)\b|\b(?:muuttui|uutta)\b[^?.!]{0,30}\btaulu\w*", re.I)
WEEK = re.compile(r"\b(?:this|last|past) week\b|\bviikolla\b|\bviikon\b|\b7 days\b", re.I)
PRIORITY = re.compile(r"\b(?:highest|top|most urgent|most important)\b[^?.!]{0,20}\b(?:priority|work|items?|cards?)\b|"
                      r"\bwhich must[- ]haves?\b|\bmust[- ]haves? (?:are )?open\b|\bopen must[- ]haves?\b|"
                      r"\b(?:p0|p1|critical) (?:items?|work|cards?)\b", re.I)
SIZE = re.compile(r"\bhow (?:big|large) is ([A-Z][A-Z0-9]{0,9}-\d{1,5})\b|\bsize of ([A-Z][A-Z0-9]{0,9}-\d{1,5})\b",
                  re.I)
SHOWN = 6


def _line(c: dict[str, Any]) -> str:
    return (f"- {c.get('code') or ''} {c.get('title')}".replace("-  ", "- ")
            + (f" ({c['column'].replace('_', ' ')}" + (f", from {c['from'].replace('_', ' ')}" if c.get("from") else "")
               + ")"))


def _since_lines(title: str, r: dict[str, Any]) -> list[str]:
    c, base = r["counts"], r["baseline"]
    extra = f"; {base['said']}" if base.get("said") else ""
    lines = [f"{title}'s Board {r['window']}: {c['new']} new, {c['moved']} moved, {c['closed']} done or gone "
             f"(scan {r['latest']['id']} against {base['id']}{extra})."]
    lines += [_line(x) for x in r["new"][:SHOWN]] + [_line(x) for x in r["moved"][:SHOWN]]
    if r["closed"]:
        closed = ", ".join(str(x.get("code") or x.get("title"))[:40] for x in r["closed"][:8])
        lines.append(f"Done or gone: {closed}")
    return lines


def since(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import scan_history
    from kernel.status_chat import _out, _title, scan_proposal

    if not SINCE.search(q) or re.search(r"\bagents?\b", q, re.I):
        return None
    r = scan_history.since(project, 168 if WEEK.search(q) else 24)
    route = f"#/p/{project.pid}/board"
    if not r["measured"]:
        return _out(f"What changed on {_title(project)}'s Board {r['window']} is not measured: {r['why']}.", route,
                    "board_since", [scan_proposal(factory, project, persona)])
    lines = _since_lines(_title(project), r)
    if r["stale"]:
        lines.append("The last scan is over a day old: scan now for what changed since.")
        return _out("\n".join(lines), route, "board_since", [scan_proposal(factory, project, persona)])
    doing = next((x for x in r["new"] + r["moved"] if x["column"] == "in_progress"), None)
    nxt = f"Next: open {doing.get('code') or doing['title']} (in progress)." if doing else \
        "Next: open the new cards on the Board (Since yesterday, + new)."
    lines.append(nxt)
    return _out("\n".join(lines), route, "board_since")


def _open(project: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from kernel import organic_board

    b = organic_board.board(project, "priority")
    return b, [c for c in b.get("cards") or [] if c.get("column") != "done"]


def _prio_line(c: dict[str, Any]) -> str:
    from kernel import board_rank

    owner = f", {c['owner']}" if c.get("owner") else ", no owner"
    code = f"{c['code']} " if c.get("code") else ""
    return f"- {board_rank.label(c['priority'])}: {code}{c['title']} ({c['column'].replace('_', ' ')}{owner})"


def _prio_next(ranked: list[dict[str, Any]]) -> str:
    first = next((c for c in ranked if c["column"] == "in_progress"), None) or \
        next((c for c in ranked if not c.get("owner")), None) or ranked[0]
    tag = " (in progress)" if first["column"] == "in_progress" else \
        (" (no owner yet)" if not first.get("owner") else "")
    return f"Next: open {first.get('code') or first['title']}{tag} on the Board, grouped by priority."


def priority(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import board_rank
    from kernel.status_chat import _out, _title, scan_proposal

    if not PRIORITY.search(q):
        return None
    b, cards = _open(project)
    route = f"#/p/{project.pid}/board?group=priority"
    if not b.get("scanned"):
        return _out(f"{_title(project)} was never scanned, so its own priorities are not read yet.", route,
                    "project_scan", [scan_proposal(factory, project, persona)])
    musts = re.search(r"must", q, re.I) is not None
    ranked = [c for c in cards if board_rank.rank(c.get("priority")) is not None
              and (not musts or board_rank.rank(c.get("priority")) == 0)]
    if not ranked:
        kind = " of must" if musts else ""
        return _out(f"None of {_title(project)}'s {len(cards)} open cards says a priority{kind} "
                    "(not measured, never guessed): give items a priority (MoSCoW, P0-P3, high/low) in their records, "
                    "or (P1) / [must] in a task list line.", route, "board_group")
    lines = [f"{_title(project)}'s open work by its own priority ({len(ranked)} of {len(cards)} say one):"]
    lines += [_prio_line(c) for c in ranked[:SHOWN]] + [_prio_next(ranked)]
    return _out("\n".join(lines), route, "board_group")


def size(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel.status_chat import _out, _title

    m = SIZE.search(q)
    if not m:
        return None
    code = next(g for g in m.groups() if g).upper()
    _, cards = _open(project)
    hit = next((c for c in cards if str(c.get("code") or "").upper() == code), None)
    route = f"#/p/{project.pid}/board"
    if hit is None:
        return _out(f"{code} is not an open card on {_title(project)}'s Board (from its last scan).", route,
                    "ob_card_open")
    epic = (f" Epic {hit['epic']}" + (f" ({hit['epic_title']}" + (f", {hit['epic_stage']}" if hit.get("epic_stage")
                                                                    else "") + ")" if hit.get("epic_title") else "")
            + ".") if hit.get("epic") else ""
    return _out(f"{code} {hit['title']}: size {hit.get('size') or 'not said'}, priority "
                f"{hit.get('priority') or 'not said'}, {hit['column'].replace('_', ' ')}.{epic}", route, "ob_card_open")


def first(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """The Board's priority answer before "what to fix first" reads a priority question (kernel/assistant_status.py):
    only for the project's own work (items, cards, must-haves), never fixes or findings."""
    from kernel.learn import FACTORY_PID

    q = " ".join(str(question or "").split())
    if project is None or project.pid == FACTORY_PID or re.search(r"\b(?:fix\w*|findings?)\b", q, re.I):
        return None
    return priority(factory, project, persona, q)


def answer(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The first of since, priority and size that takes the question (ask_state's topic shape)."""
    for handle in (since, priority, size):
        got = handle(factory, project, persona, q)
        if got is not None:
            return got
    return None


__all__ = ["PRIORITY", "SINCE", "SIZE", "answer", "priority", "since", "size"]
