"""Ask Rihma's answers by rule for the Board's variants and the board kept outside git (FR-STA2, FR-XBD1,
FR-STA1-AC-18), tried right after the Board's own work (kernel/assistant_chain.py): board variants and the
discipline board (kernel/discipline_chat.py), keeping the external board in step (kernel/board_sync_chat.py) and what
is on it, its data model and its export imported (kernel/external_board_chat.py). Each returns its answer when the
question is its own, else None. Nothing is written until a person confirms.
"""

from __future__ import annotations

from typing import Any

from kernel import board_sync_chat, discipline_chat, external_board_chat

ANSWERERS = (discipline_chat.answer, external_board_chat.answer, board_sync_chat.answer)
OPS = {**discipline_chat.OPS, **board_sync_chat.OPS, **external_board_chat.OPS}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The first of these answers that takes the question."""
    for ask in ANSWERERS:
        got = ask(factory, question, project, persona)
        if got:
            return got
    return None


__all__ = ["ANSWERERS", "OPS", "answer"]
