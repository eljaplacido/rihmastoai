"""Ask Rihma for a persona's fix queue by rule (FR-FIX1-AC-9; kernel/fix_queue.py), called by kernel/fixes_chat.py.

"What should I fix first as IT?", "my fix queue", "what is in the developer's fix queue?": the queue of the persona
named, else the asker's, most impact first. The first of the persona's own is proposed as ``apply_fixes`` (a critical
one on one project only), signed when the person confirms; how many wait on others to confirm, and whose they are,
is said; Take me there opens Insights with that persona's lens, where the queue is drawn (fix_queue). Asked by a
persona for another persona's queue, nothing is proposed: it is theirs to confirm.
"""

from __future__ import annotations

import re
from typing import Any

QUEUE = re.compile(r"\b(fix(es)? queue|queue of fixes|what should (i|we) fix first as|fix first as (an? |the )?"
                   r"[\w ]+|(my|our) fixes)\b", re.I)
SHOWN = 5


def asks(question: str) -> bool:
    return bool(QUEUE.search(str(question or "")))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """The named (or asking) persona's fix queue, its first own fix proposed when it is the asker's."""
    from kernel import fix_queue
    from kernel.insights_chat import persona_in

    who = persona_in(question, persona)
    got = fix_queue.queue(factory, project, who)
    lines = [got["line"]]
    for r in got["rows"][:SHOWN]:
        whose = "yours" if r["yours"] else "for " + " or ".join(p.replace("_", " ") for p in r["may_confirm"])
        lines.append(f"{r['rank']}. {r['title']} ({fix_queue.GROUPS[r['group']]}, {r['impact_said']}, {whose})")
    first = next((r for r in got["rows"] if r["yours"]), None)
    propose = []
    if first is not None and who == persona:
        from kernel import fixes_chat

        p = fixes_chat._proposal(factory, first, persona, project)
        propose = [p] if p else []
        lines.append(f"Next: apply {first['title']}: confirm below, signed once.")
    elif first is not None:
        lines.append(f"These are the {who.replace('_', ' ')}'s to confirm: switch persona to act, or ask them.")
    from kernel.insights_lens import lens_of

    pid = project.pid if project is not None else None
    route = f"#/p/{pid}/insights?lens={lens_of(who)}" if pid else f"#/insights?lens={lens_of(who)}"
    return {"answer": "\n".join(lines), "navigate": {"route": route, "control": "fix_queue"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["fix_queue"],
            "queue": {"persona": who, "rows": [r["id"] for r in got["rows"]]}}


__all__ = ["QUEUE", "answer", "asks"]
