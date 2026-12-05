"""Ask Rihma about the Board's other cards (FR-OBD1-AC-1, AC-6): its commits, hosted issues and pull requests,
Rihma's proposals and the sessions read live.

``board_lines`` adds to the Board's answer (kernel/status_chat.py) the cards by source, named (commits, issues, pull
requests, Rihma's proposals, active sessions), what could not be read with why (not measured, never 0) and, by rule,
the next step for an active session with no to-do list: its lane in the Swarm, or a to-do list in the session.
``answer`` takes "what does Rihma propose on the board?": the proposal cards, each with its impact, and the one
signed apply that does them (``apply_fixes``, the same as the card's Apply button). Nothing is written until a
person confirms.
"""

from __future__ import annotations

import re
from typing import Any

ASKED = re.compile(r"\b(?:what|which)\b.{0,40}\b(?:rihma|you)\b.{0,20}\b(?:propos\w*|suggest\w*)\b.{0,30}\bboard\b|"
                   r"\b(?:rihma'?s? )?proposals? on the board\b", re.I)
NAMES = {"commit": ("commit", "commits"), "hosted_issue": ("hosted issue", "hosted issues"),
         "hosted_pr": ("pull request", "pull requests"), "rihma_proposal": ("Rihma proposal", "Rihma proposals"),
         "agent_session": ("active session read live", "active sessions read live"),
         "own": ("from its own work lists", "from its own work lists"),
         "own_source": ("from a source Rihmasto reads", "from sources Rihmasto reads"),
         "session_todo": ("agent to-do", "agent to-dos"), "agent_memory": ("agent next step", "agent next steps")}


def _named(kind: str, n: int) -> str:
    one, many = NAMES.get(kind, (kind, kind))
    return f"{n} {one if n == 1 else many}"


def board_lines(p: Any, b: dict[str, Any]) -> list[str]:
    """The Board's cards by source, what was not read and why, and the next step for live sessions."""
    by: dict[str, int] = {}
    for c in b.get("cards") or []:
        k = str((c.get("source") or {}).get("kind") or "")
        by[k] = by.get(k, 0) + 1
    lines = ["By source: " + ", ".join(_named(k, n) for k, n in sorted(by.items(), key=lambda x: -x[1]))] if by else []
    for u in b.get("unread") or []:
        lines.append(f"Not read ({u.get('source')}): {u.get('why')}.")
    live = by.get("agent_session", 0)
    if live:
        lines.append(f"Next: {live} active session(s) work on it with no to-do list on the Board: open its lane in the "
                     f"Swarm (#/p/{p.pid}/swarm) to see what it is doing now or nudge it; a to-do list in the session "
                     "(TodoWrite) puts each item on the Board as its own card.")
    if b.get("proposed"):
        lines.append(f"The scan proposes {b['proposed']} card(s) nobody accepted or dismissed yet: \"what did the scan "
                     "propose?\" lists them.")
    return lines


def _fix(c: dict[str, Any]) -> dict[str, Any]:
    return c.get("fix") or {}


def _apply(factory: Any, project: Any, persona: str, mine: list[dict[str, Any]]) -> tuple[str, list[Any]]:
    """The proposals named with their impact, and the one signed apply that does them."""
    from kernel import assistant_ops

    if not mine:
        return "Rihma proposes nothing on this Board now: no fix is ranked for this project.", []
    lines = [f"- {c['title']} ({_fix(c).get('impact') or 'impact not said'})" for c in mine]
    fixes = [str(_fix(c)["id"]) for c in mine if _fix(c).get("id")]
    prop = assistant_ops.proposal(factory, "apply_fixes", {"fixes": fixes, "projects": [project.pid]},
                                  persona=persona, summary=f"Apply Rihma's {len(fixes)} proposal(s) here")
    return (f"Rihma proposes {len(mine)} card(s) on the Board, marked as proposals, never mixed into the project's "
            "own work:\n" + "\n".join(lines) + "\nApply them below, or one by one with Apply on its card.", [prop])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Rihma's proposals on the Board, with the apply that does them, or None when not asked."""
    if project is None or not ASKED.search(str(question or "")):
        return None
    from kernel import organic_board

    b = organic_board.board(project)
    nav = {"route": f"#/p/{project.pid}/board", "control": "ob_proposal_apply"}
    base = {"navigate": nav, "dropped": [], "sources": [], "by": "rule", "matches": ["ob_proposal_apply"]}
    if not b.get("scanned"):
        from kernel.status_chat import scan_proposal

        said, propose = ("The Board is not scanned yet, so Rihma's proposals are not on it. Scan it first.",
                         [scan_proposal(factory, project, persona)])
    else:
        mine = [c for c in b.get("cards") or [] if (c.get("source") or {}).get("kind") == "rihma_proposal"]
        said, propose = _apply(factory, project, persona, mine)
    return base | {"answer": said, "propose": [x for x in propose if x]}


__all__ = ["answer", "board_lines"]
