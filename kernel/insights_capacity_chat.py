"""Ask Rihma's by-rule answers for insights per role, judgement, attention, the fix queue and capacity, tried in one
slot of kernel/assistant_chain.py's early answerers (before the portfolio and the generic record answers, which would
take their words otherwise).

In order:

0. an issue found in play, reported in words (kernel/playtest_issue_chat.py, FR-INS2-AC-10);
1. a card of the product owner's, operations' or compliance's lens, or the AI architect's convergence card, asked in
   its own words (its Ask Rihma button): that card's answer (kernel/insights_chat.py, FR-INS2-AC-8, AC-9);
2. judgement: rubber-stamping, missing viewpoints, who produced, judged or decided a card, inviting a viewpoint
   (kernel/judgement_chat.py, FR-JDG1);
3. which project needs attention most, what needs attention here, scan the stale or every project
   (kernel/attention_chat.py, FR-STA1-AC-15, AC-16);
4. a persona's fix queue (kernel/fix_queue_chat.py, FR-FIX1-AC-9);
5. capacity: how capacity is shared, which model is reliable, the shared quota (kernel/yield_chat.py, FR-F1,
   FR-QTA1).

Each returns None when the words are not its own; then the chain goes on as before.
"""

from __future__ import annotations

from typing import Any

ROLE_CARDS = frozenset({"converge", "trace", "changed", "viewpoints", "basics", "proven", "trail", "live", "incidents",
                        "automations"})


def _role_card(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import insights_chat

    if insights_chat.card_of(question) in ROLE_CARDS or insights_chat.CONVERGE.search(str(question or "")):
        return insights_chat.answer(factory, question, project, persona)
    return None


def _issue(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import insights_chat, playtest_issue_chat

    return playtest_issue_chat.answer(factory, question, insights_chat._here(factory, project, question), persona)


def _fix_queue(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import fix_queue_chat, fixes_chat

    if not fix_queue_chat.asks(question):
        return None
    here = fixes_chat._named(factory, question, project) or (project if project is not None and not
                                                             project.pid.startswith("_") else None)
    return fix_queue_chat.answer(factory, question, here, persona)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The first of these answers that takes the question, or None."""
    from kernel import attention_chat, judgement_chat, yield_chat

    for one in (_role_card, _issue, judgement_chat.answer, attention_chat.answer, _fix_queue, yield_chat.answer):
        got = one(factory, question, project, persona)
        if got:
            return got
    return None


__all__ = ["ROLE_CARDS", "answer"]
