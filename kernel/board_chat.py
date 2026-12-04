"""Ask Rihma's answers by rule for the organic board's own work (FR-OBD1), tried before the status area's answer
(kernel/assistant_chain.py): moving a card (kernel/board_move_chat.py), the scan's proposals
(kernel/scan_proposals_chat.py; its Restore, Not this source and own-records setting in
kernel/scan_proposals_more_chat.py), the Board in a session's start and end (kernel/board_hooks_chat.py), the lane
choices kept per person (kernel/board_prefs_chat.py), Rihma's proposals on the Board (kernel/board_more_chat.py) and
a scan's delivery documents (kernel/scan_structure_chat.py). Each returns its answer when the question is its own,
else None. Nothing is written until a person confirms.
"""

from __future__ import annotations

from typing import Any

from kernel import (
    board_hooks_chat,
    board_more_chat,
    board_move_chat,
    board_prefs_chat,
    scan_proposals_chat,
    scan_proposals_more_chat,
    scan_structure_chat,
)

ANSWERERS = (board_move_chat.answer, scan_proposals_more_chat.answer, scan_proposals_chat.answer,
             board_hooks_chat.answer, board_prefs_chat.answer, board_more_chat.answer, scan_structure_chat.answer)
OPS = {**board_move_chat.OPS, **scan_proposals_chat.OPS, **scan_proposals_more_chat.OPS, **board_hooks_chat.OPS,
       **board_prefs_chat.OPS}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The first of the Board's answers that takes the question, on the project it names or the open one."""
    from kernel.status_chat import _project

    p = _project(factory, project, str(question or ""))
    if p is None:
        return None
    for ask in ANSWERERS:
        got = ask(factory, question, p, persona)
        if got:
            return got
    return None


__all__ = ["ANSWERERS", "OPS", "answer"]
