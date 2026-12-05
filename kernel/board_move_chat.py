"""Ask Rihma moves a card on the organic board (FR-OBD1-AC-2): "move S1-22 to review", "mark "fix login" as done".

The card is found in the latest scan by its code, else by the words of its title; the request proposes
``move_board_card`` (the same signed route as the card's one-click move and the drawer's Move to), and "undo the move
of S1-22" proposes ``unmove_board_card``. An ambiguous request lists the candidates with their codes; a project never
scanned proposes the scan first. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "move_board_card": ("Move a card on the Board", "POST", "/api/projects/{pid}/board/organic/move", ("card", "to"),
                        ("card", "to"), "board_move"),
    "unmove_board_card": ("Take a card's move back", "POST", "/api/projects/{pid}/board/organic/unmove", ("card",),
                          ("card",), "board_unmove"),
}
COLS = {"backlog": "backlog", "to do": "backlog", "todo": "backlog", "in progress": "in_progress",
        "in-progress": "in_progress", "doing": "in_progress", "started": "in_progress", "review": "review",
        "in review": "review", "done": "done", "finished": "done", "complete": "done", "completed": "done"}
_COL = "|".join(sorted((re.escape(k) for k in COLS), key=len, reverse=True))
MOVE = re.compile(rf"^\s*(?:please\s+)?(?:move|put|drag|mark|set)\s+(?P<what>.+?)\s+(?:to|as|into|in)\s+"
                  rf"(?:the\s+)?(?P<col>{_COL})(?:\s+(?:column|lane))?\s*[.!?]?\s*$", re.I)
UNDO = re.compile(r"^\s*(?:undo|take back|revert)\s+(?:the\s+)?move\s+(?:of\s+)?(?P<what>.+?)\s*[.!?]?\s*$", re.I)
CODE = re.compile(r"^[#]?[A-Za-z][A-Za-z0-9]{0,9}-\d{1,6}$|^#\d{1,6}$")
BOARD = re.compile(r"\b(?:board|card)\b", re.I)
_STOP = {"the", "a", "an", "card", "task", "item", "on", "board", "this", "that"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP}


def candidates(cards: list[dict[str, Any]], what: str) -> list[dict[str, Any]]:
    """The cards the words name: by code, else every card whose title holds all the words."""
    said = what.strip().strip("\"'“”")
    if CODE.match(said):
        return [c for c in cards if str(c.get("code") or "").lower() == said.lower()]
    want = _words(said)
    if not want:
        return []
    exact = [c for c in cards if str(c.get("title") or "").strip().lower() == said.lower()]
    return exact or [c for c in cards if want <= _words(str(c.get("title") or ""))]


def _out(text: str, pid: str, propose: list[Any]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/board", "control": "board_move"},
            "propose": [p for p in propose if p], "dropped": [], "sources": [], "by": "rule", "matches": ["board_move"]}


def _label(c: dict[str, Any]) -> str:
    return (f"{c['code']} " if c.get("code") else "") + f"\"{c.get('title')}\""


def _never(factory: Any, project: Any, persona: str, board_said: bool) -> dict[str, Any] | None:
    from kernel.status_chat import scan_proposal

    if not board_said:
        return None    # "mark T-001 as done" on a project never scanned: a task's own answer, not the Board's
    return _out("This project was never scanned, so its cards are not on the Board yet: scan it first, then move "
                "the card.", project.pid, [scan_proposal(factory, project, persona)])


def _find(project: Any, doc: dict[str, Any], what: str, undo: bool) -> list[dict[str, Any]]:
    from kernel import board_moves

    pool = doc.get("cards") or []
    if undo:
        moved = board_moves.moves(project)
        pool = [c for c in pool if c.get("id") in moved]
    return candidates(pool, what)


def _not_one(found: list[dict[str, Any]], what: str, undo: bool, pid: str) -> dict[str, Any]:
    if not found:
        return _out(f"No card on the Board is {what.strip()}" + (" with a move to take back" if undo else "")
                    + ". Say its code (S1-2) or the words of its title.", pid, [])
    rows = "\n".join(f"- {_label(c)} ({c['column'].replace('_', ' ')}, {c.get('part')})" for c in found[:8])
    return _out(f"{len(found)} cards fit \"{what.strip()}\"; say which by its code:\n{rows}", pid, [])


def _propose(factory: Any, project: Any, persona: str, c: dict[str, Any], to: str | None) -> dict[str, Any]:
    from kernel import assistant_ops

    where = c["column"].replace("_", " ")
    if to is None:
        p = assistant_ops.proposal(factory, "unmove_board_card", {"card": c["id"]}, persona=persona,
                                   project=project, summary=f"Take back the move of {_label(c)}")
        return _out(f"{_label(c)} goes back where its own source puts it ({where}). Confirm below.", project.pid, [p])
    p = assistant_ops.proposal(factory, "move_board_card", {"card": c["id"], "to": to}, persona=persona,
                               project=project, summary=f"Move {_label(c)} to {to.replace('_', ' ')}")
    word = c.get("status") or "none"
    return _out(f"{_label(c)} is in {where} (its own word: {word}). Moving it to {to.replace('_', ' ')} is signed and "
                "kept in Rihmasto's records, not its files; once its own source says something else, the source "
                "wins. Confirm below.", project.pid, [p])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A move (or its undo) proposed, or None when the words do not ask to move a card."""
    q = str(question or "")
    m, u = MOVE.match(q), UNDO.match(q)
    got = m or u
    if project is None or got is None:
        return None
    from kernel import project_scan

    doc = project_scan.latest(project)
    board_said = BOARD.search(q) is not None   # "the card ... on the board": the Board's even when nothing fits
    if doc is None:
        return _never(factory, project, persona, board_said)
    what = got.group("what")
    found = _find(project, doc, what, u is not None)
    own_task = what.strip().upper() in {str(t).upper() for t in (project.read("tasks.json", {}) or {})}
    if (not found or own_task) and not board_said:
        return None     # a task Rihmasto keeps itself ("mark T-001 as done") is the task's own answer
    if len(found) != 1:
        return _not_one(found, what, u is not None, project.pid)
    return _propose(factory, project, persona, found[0], COLS[m.group("col").lower()] if m else None)


__all__ = ["OPS", "answer", "candidates"]
