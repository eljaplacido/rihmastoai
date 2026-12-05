"""Ask Rihma acts on the Square's signals and themes in the person's words (FR-SGA1): one hook for kernel/signals_chat.py.

In order: a mark on a collected signal (told, reopen, not noise: kernel/signal_marks_chat.py), a tester's verdict on
a fix (kernel/try_chat.py), a theme renamed, merged, marked noise or every theme made a change
(kernel/signal_theme_chat.py), and how much arrives each week (kernel/signal_volume_chat.py). ``OPS`` are their
signed operations, merged into kernel/signals_chat.py ``OPS`` and so into Ask Rihma's.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_marks_chat, signal_theme_chat, signal_volume_chat, try_chat

OPS = {**signal_marks_chat.OPS, **signal_theme_chat.OPS, **try_chat.OPS}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The first of these answers that takes the question, or None."""
    return (signal_marks_chat.answer(factory, question, project, persona)
            or (try_chat.answer(factory, question, project, persona, None) if try_chat.REF.search(question or "")
                else None)
            or signal_theme_chat.answer(factory, question, project, persona)
            or signal_volume_chat.answer(factory, question, project, persona))


__all__ = ["OPS", "answer"]
