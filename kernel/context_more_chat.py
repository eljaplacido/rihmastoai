"""Ask Rihma's answerers for knowledge given to the agents, compression findings, what Rihmasto captured and a
project's own requirements against the contract, in that order (one slot of kernel/assistant_chain.py).

- kernel/context_knowledge_chat.py: tell the agents, take it back, what they were told (FR-CTX1-AC-9);
- kernel/context_findings_chat.py: the compression findings grouped, one filed as a change on Rihmasto
  (FR-CTX1-AC-10);
- kernel/capture_chat.py: what context Rihmasto captured and what is missing, with next steps (FR-CAP1);
- kernel/own_reqs_chat.py: the project's own requirements against the contract, and importing them (FR-SRC1).

Each returns None for a question that is not its own.
"""

from __future__ import annotations

from typing import Any


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import capture_chat, context_findings_chat, context_knowledge_chat, own_reqs_chat

    for got in (lambda: context_knowledge_chat.answer(factory, project, question, persona),
                lambda: context_findings_chat.answer(factory, question, project, persona),
                lambda: capture_chat.answer(factory, question, project, persona),
                lambda: own_reqs_chat.answer(factory, question, project, persona)):
        out = got()
        if out is not None:
            return out
    return None


__all__ = ["answer"]
