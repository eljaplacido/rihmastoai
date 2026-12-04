"""Ask Rihma's answerers for stage 8, model versions and the causal layer, in one slot of kernel/assistant_chain.py.

In order: a project's maturity, mode and title in a person's own words (kernel/settings_chat.py, FR-SCH1), a project
in service (kernel/maintain_chat.py, FR-STG8), its model versions and drift (kernel/model_versions_chat.py, FR-MLO1,
FR-MLO3), and the causal answers (kernel/causal_chat.py, FR-CAU1, FR-CAU2, FR-G9). The first that takes the question
answers; each reads by rule and writes nothing.
"""

from __future__ import annotations

import importlib
from typing import Any

ANSWERERS = ("kernel.settings_chat", "kernel.maintain_chat", "kernel.model_versions_chat", "kernel.causal_chat")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    for name in ANSWERERS:
        got: dict[str, Any] | None = importlib.import_module(name).answer(factory, question, project, persona)
        if got:
            return got
    return None
