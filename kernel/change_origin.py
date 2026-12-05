"""Where a change came from, said on its card and in Ask Rihma (FR-SIG1-AC-17, M-249).

A change made from a Square theme (kernel/signal_themes.py ``to_change``) keeps the theme's key, its label and the
signals it was made from in its payload, but nothing read them back. ``origin(card)`` says it: "From the Square
theme "<label>" (N signals)", with the route to the theme on the Square; ``answer`` takes "where did C-0012 come
from?" for the open project. A change with no theme says who filed it. Read-only.
"""

from __future__ import annotations

import re
from typing import Any

ASK = re.compile(r"\bwhere (?:did|does) (?:change )?(C-\d{1,6}) come from\b|\b(?:origin|source) of (?:change )?"
                 r"(C-\d{1,6})\b|\bwhy (?:was|is) (C-\d{1,6}) (?:made|filed|there)\b", re.I)


def origin(card: dict[str, Any], pid: str) -> dict[str, Any] | None:
    """The theme a change was made from, its signals and where to see it; None when it came from no theme."""
    pl = card.get("payload") or {}
    if not pl.get("theme"):
        return None
    signals = [str(s) for s in pl.get("signals") or []]
    label = str(pl.get("theme_label") or pl["theme"])
    n = len(signals)
    return {"theme": pl["theme"], "label": label, "signals": signals, "count": n,
            "route": f"#/square?project={pid}&theme={pl['theme']}",
            "said": f"From the Square theme \u201c{label}\u201d ({n} signal{'s' if n != 1 else ''})"}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    m = ASK.search(str(question or ""))
    if not m or project is None:
        return None
    from kernel.canon import Canon

    cid = next(g for g in m.groups() if g).upper()
    try:
        card = Canon(project).get_card(cid)
    except KeyError:
        return {"answer": f"There is no change {cid} on {project.meta.get('title') or project.pid}.", "navigate":
                {"route": f"#/p/{project.pid}/changes", "control": "report"}, "propose": [], "dropped": [],
                "sources": [], "by": "rule", "matches": []}
    got = origin(card, project.pid)
    pl = card.get("payload") or {}
    if got:
        text = (f"{cid} \u201c{card.get('title')}\u201d: {got['said']}: {', '.join(got['signals'][:6])}"
                + ("..." if got["count"] > 6 else "") + ". Take me there to see the theme and its signals.")
        nav = {"route": got["route"], "control": "signal_trace"}
    else:
        who = pl.get("person") or pl.get("source") or "a person"
        text = f"{cid} \u201c{card.get('title')}\u201d was filed by {who}, from no Square theme."
        nav = {"route": f"#/p/{project.pid}/inbox/{cid}", "control": "report"}
    return {"answer": text, "navigate": nav, "propose": [], "dropped": [], "sources": [cid], "by": "rule",
            "matches": ["signal_trace"]}


__all__ = ["answer", "origin"]
