"""The idle lane line (FR-SWV1-AC-9): each idle coding session with open to-dos, how to wake it, and the words a nudge
would carry, the same on the Swarm and in Ask Rihma.

``lanes(v)`` is the rule (a coding session that is not active and has open to-dos), ``sentence(lane)`` its words
(kernel/swarm_session_chat.py ``idle_lines`` says the same), and ``idle(project, v)`` gives, for each such lane,
``{key, label, to, session, todos_open, said, prefill, reach}``: ``prefill`` is the nudge's prefilled text
(kernel/swarm_session_chat.py ``prefill``: "Carry on with <its first open to-do>, or say in the agent channel what
blocks you."). Nothing is proposed or sent: the Swarm's Nudge button opens the composer with it for the person.
An archived project has none. Reading only.
"""

from __future__ import annotations

from typing import Any

MAX_IDLE = 3


def lanes(v: dict[str, Any]) -> list[dict[str, Any]]:
    """The idle coding sessions with open to-dos, in the swarm's order."""
    return [r for r in v["lanes"] if r.get("band") == "coding" and r.get("session") and not r.get("active")
            and r.get("todos_open")]


def sentence(r: dict[str, Any]) -> str:
    return f"{r['label']} is idle with {r['todos_open']} to-do(s) open: say \"nudge {r['label']}: ...\" to wake it."


def idle(project: Any, v: dict[str, Any], rows: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Each idle session with open to-dos, its sentence and the nudge's prefilled words."""
    from kernel import swarm_session_chat

    if project.meta.get("archived"):
        return []
    rows = swarm_session_chat._rows(project) if rows is None else rows
    return [{"key": r["key"], "label": r["label"], "to": r.get("harness"), "session": str(r["session"])[:8],
             "todos_open": r["todos_open"], "said": sentence(r), "reach": r.get("reach"),
             "prefill": swarm_session_chat.prefill(r, rows.get(r["key"]) or {})} for r in lanes(v)]


def add(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    rows = {s["lane"]: s for s in ctx["found"]["sessions"]}
    v["idle"] = idle(project, v, rows)


__all__ = ["MAX_IDLE", "add", "idle", "lanes", "sentence"]
