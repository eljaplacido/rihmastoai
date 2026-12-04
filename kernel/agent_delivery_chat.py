"""Ask Rihma's answerers for work and asks delivered to agents where they are, in the order the chain asks them
(kernel/assistant_chain.py, one slot): who holds a task (FR-LND1-AC-10, kernel/task_holder_chat.py), where a named
task's hand-off stands (FR-HOF1, kernel/handoff_chat.py), a hand-off into a running session, a nudge sent again, its
answer read and replied to (FR-SWM2, kernel/swarm_delivery_chat.py), asks fetched by the agent itself (FR-XAG2,
kernel/ask_inbox_chat.py) and nudges heard on another machine (FR-RMN1, kernel/nudge_pull_chat.py). The first that
answers wins; each answers by rule from the records, or says nothing."""

from __future__ import annotations

from typing import Any


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import ask_inbox_chat, handoff_chat, nudge_pull_chat, swarm_delivery_chat, task_holder_chat

    for ask in (lambda: task_holder_chat.answer(factory, question, project, persona),
                lambda: handoff_chat.status_answer(project, question),
                lambda: swarm_delivery_chat.answer(factory, question, project, persona),
                lambda: ask_inbox_chat.answer(factory, question, project, persona),
                lambda: nudge_pull_chat.answer(factory, question, project, persona)):
        got = ask()
        if got:
            return got
    return None


__all__ = ["answer"]
