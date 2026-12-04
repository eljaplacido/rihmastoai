"""Ask Rihma keeps the Board's lane choices (FR-OBD1-AC-4): "group my board by owner", "fold the done lane".

The choice is proposed as ``save_board_prefs`` (the same signed PUT the Board makes when a person groups or folds it,
kept per person on the server, outside every ledger), with Take me there to the Board grouped that way. Nothing is
written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "save_board_prefs": ("Keep the Board's lane choices", "PUT", "/api/board/prefs", ("scope", "prefs"),
                         ("scope", "prefs"), "board_prefs"),
}
GROUP = re.compile(r"\bgroup (?:my |the |our )?board by (?P<by>part|folder|owner|epic|source|nothing|none)\b", re.I)
FOLD = re.compile(r"\b(?P<verb>fold|collapse|unfold|expand)\b (?:the |my )?done (?:lanes?|columns?|cells?)\b", re.I)
BY = {"folder": "part", "nothing": "none"}


def _out(text: str, pid: str, by: str | None, propose: list[Any]) -> dict[str, Any]:
    route = f"#/p/{pid}/board" + (f"?group={by}" if by else "")
    return {"answer": text, "navigate": {"route": route, "control": "board_prefs"},
            "propose": [p for p in propose if p], "dropped": [], "sources": [], "by": "rule",
            "matches": ["board_prefs"]}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A lane choice proposed, or None when the words do not ask for one."""
    q = str(question or "")
    g, f = GROUP.search(q), FOLD.search(q)
    if project is None or not (g or f):
        return None
    from kernel import assistant_ops

    if g:
        by = BY.get(g.group("by").lower(), g.group("by").lower())
        prefs: dict[str, Any] = {"by": by}
        said = f"Group the Board by {by}: each {by} becomes a swimlane with its counts per column."
    else:
        fold = f.group("verb").lower() in ("fold", "collapse")   # type: ignore[union-attr]
        by = None
        prefs = {"open": []} if fold else {"compact": False}
        said = ("Fold the Done cells to their count in every lane." if fold else
                "Done cells open on a click each (\"N done cards: show\"); full cards are kept for you.")
    p = assistant_ops.proposal(factory, "save_board_prefs", {"scope": project.pid, "prefs": prefs}, persona=persona,
                               project=project, summary="Keep this on the Board: " + said[:80])
    return _out(f"{said} It is kept for you on the server, so it follows you to any browser (never in a ledger). "
                "Confirm below, or Take me there.", project.pid, by, [p])


__all__ = ["OPS", "answer"]
