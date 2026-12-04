"""A hand-off's tracker where the work is (FR-HOF1): on the task's panel and on the channel's hand-off message.

The Board and the Overview's status card draw every hand-off's steps (kernel/handoff_state.py ``states``: copied,
picked up, working, answered, done, or stale with what to do). A person who opens the task, or reads the hand-off in
the agent channel, saw only "Hand it to a coding agent" or a plain chip. These read the same states, filtered:

- ``of_task``: the hand-offs of one task (its id on the hand-off), newest first;
- ``of_message``: the hand-off a channel message is (its message id);
- ``every``: all of them, as the Board lists them.

Reading only; a store that cannot be read gives none, never an error in the panel.
"""

from __future__ import annotations

import re
from typing import Any

TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}\Z")
MESSAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}\Z")


def _states(project: Any) -> list[dict[str, Any]]:
    from kernel import handoff_state

    try:
        return handoff_state.states(project)
    except (OSError, ValueError):
        return []


def of_task(project: Any, tid: str) -> list[dict[str, Any]]:
    """Every hand-off of the task, newest first, each as the Board shows it."""
    key = str(tid or "").strip()
    if not TASK.match(key):
        return []
    return [s for s in _states(project) if str(s.get("task") or "").upper() == key.upper()]


def of_message(project: Any, mid: str) -> list[dict[str, Any]]:
    """The hand-off the channel message ``mid`` gave, as the Board shows it (none for any other message)."""
    key = str(mid or "").strip()
    if not MESSAGE.match(key):
        return []
    return [s for s in _states(project) if s.get("handoff") == key]


def every(project: Any) -> list[dict[str, Any]]:
    """Every hand-off of the project, newest first, as the Board shows them."""
    return _states(project)


def said(state: dict[str, Any]) -> str:
    """One hand-off in words, step by step, with its next step: what Ask Rihma says of it."""
    steps = "; ".join(f"{s.get('word') or s['id']}: {s.get('evidence') or ''}".rstrip(": ")
                      + (f" at {str(s['at'])[11:16]}" if s.get("at") else "") for s in state.get("steps") or [])
    nxt = (state.get("next") or [{}])[0].get("label")
    return f"{state['said']} {steps}." + (f" Next: {nxt}." if nxt else "")


__all__ = ["every", "of_message", "of_task", "said"]
