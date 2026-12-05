"""Ask Rihma's early answerers of the automations, IT and agent observability build (wave 5), in their order.

One entry in kernel/assistant_chain.py ``_early`` runs them before the state and do answerers, so a question that
names a GPU, a notification channel, a CI run or hook to trace, or uptime, an error rate or replication is answered
from its own records first:

- "do I need a GPU?" (kernel/gpu_chat.py, FR-SET1-AC-14);
- "why wasn't I alerted?", "send failure alerts to Slack" (kernel/notify_chat.py, FR-NOT1);
- "trace the last CI run of CI", "show the output of AU-005-3" (kernel/run_trace_chat.py, FR-AUM1-AC-14);
- "what is the uptime?" (kernel/itops_chat.py ``figures_first``, FR-ITO1-AC-9).
"""

from __future__ import annotations

from typing import Any


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import gpu_chat, itops_chat, notify_chat, run_trace_chat

    return (gpu_chat.answer(factory, question, project, persona)
            or notify_chat.answer(factory, question, project, persona)
            or run_trace_chat.answer(factory, question, project)
            or itops_chat.figures_first(factory, question, project, persona))


__all__ = ["answer"]
