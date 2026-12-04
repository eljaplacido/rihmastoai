"""The governance, feedback and teams build's Ask Rihma answerers, in one slot of kernel/assistant_chain.py: how clear a
view is (kernel/view_rubric_chat.py, FR-CLR1), research and its sources (kernel/research_chat.py, FR-RSH1), the risk
matrix (kernel/risk_chat.py, FR-ITR1) and Telegram replies (kernel/telegram_chat.py, FR-ITR1). The first that takes
the question answers; each is by rule from the real records.
"""

from __future__ import annotations

import importlib
from typing import Any

ANSWERERS = ("kernel.view_rubric_chat", "kernel.risk_chat", "kernel.research_chat", "kernel.telegram_chat")
# The operations their proposals carry (kernel/assistant_ops.py folds them in, in its w5-gft block).
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {}
for _name in ("kernel.research_chat", "kernel.telegram_chat"):
    OPS.update(importlib.import_module(_name).OPS)


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict | None:
    for name in ANSWERERS:
        mod = importlib.import_module(name)
        got = mod.answer(factory, question, project, persona, view)
        if got:
            return got
    return None


__all__ = ["ANSWERERS", "OPS", "answer"]
