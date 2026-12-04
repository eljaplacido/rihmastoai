"""Ask Rihma's by-rule answers on a project's readiness and understanding, tried right after the status answers
(kernel/assistant.py ``ask``): readiness now vs should (FR-RDY1), a tab's own now vs should (FR-TAB1), what proves an
evidence control (FR-BIZ1-AC-12), where a project lives and which project a folder is (FR-WHR1-AC-7), and what kind of
problem it is, Cynefin as advice (FR-CYN1). What Rihmasto understood, per role (FR-UND1), is answered with the status
answers (kernel/assistant_status.py), and a question nothing matched by kernel/ask_clueless.py.

Each answerer has narrow words and returns None for anything else, so the answers after it keep their questions.
"""

from __future__ import annotations

from typing import Any

from kernel import cynefin_chat, evidence_chat, readiness_chat, tab_compare_chat, where_chat

# where_chat first: "which project is <folder>?" names a path, and a path's words (a folder named readiness) are
# not the question's words
ANSWERERS = (where_chat.answer, readiness_chat.answer, tab_compare_chat.answer, evidence_chat.answer,
             cynefin_chat.answer)


def first(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The first of these answers that takes the question, or None."""
    if str(question or "").lstrip().startswith("[UI focus"):
        return None
    for answer in ANSWERERS:
        got = answer(factory, question, project, persona or "developer")
        if got is not None:
            return got
    return None
