"""Ask Rihma how clear a view is (M-015, FR-CLR1): "how clear is the Health view?", "which views are unclear?" and
"why is this view confusing?" (the view the person has open), answered by rule from kernel/view_rubric.py: what the
view misses of the seven criteria, and the next step: file it as feedback (proposed, signed when confirmed) or open
the view.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import view_rubric as vr

_WHICH = re.compile(r"\b(which|what) views?\b.{0,40}\b(unclear|confusing|least clear|not clear|hard)\b|"
                    r"\bclarity (by|per|of every) view\b|\bunclear views?\b", re.I)
_HOW = re.compile(r"\bhow clear is\b|\bclarity of\b|\bis (the )?.{1,40} view (clear|confusing|unclear)\b|"
                  r"\bwhy is (this|the|that) .{0,40}\bview\b.{0,20}\b(confusing|unclear|hard)\b|"
                  r"\bwhy is (this|that) (view|page) (confusing|unclear|hard to)\b", re.I)
_THIS = re.compile(r"\b(this|that) (view|page)\b", re.I)
SHOWN = 8


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict | None:
    q = str(question or "")
    if _WHICH.search(q):
        return _which(factory, persona)
    if not _HOW.search(q):
        return None
    here = project is not None
    named = vr.find(_THIS.sub(" ", q), here) or (vr.find(str(view), here) if view and _THIS.search(q) else None)
    if named is None:
        return _out("Which view? Say its name, as \"how clear is the Health view?\", or ask from the view itself: "
                    "\"why is this view confusing?\". \"Which views are unclear?\" lists the least clear first.",
                    "#/insights", [])
    return _one(factory, named, project, persona)


def _one(factory: Any, view: dict[str, Any], project: Any, persona: str) -> dict:
    rows = vr.score(view["id"])
    if not rows:
        return _out(f"{view.get('label')} is not a view I can score.", "#/insights", [])
    row = rows[0]
    route = str(row["route"] or "#/home")
    if "{pid}" in route:
        route = route.replace("{pid}", project.pid) if project is not None else "#/projects"
    if not row["missing"]:
        return _out(f"{row['label']} meets all seven clarity criteria: its purpose is said, it has something to "
                    "do, its empty state, scope, not-measured figures, Ask Rihma and a guide. If it still confuses "
                    "you, say what and I file it as feedback.", route, [])
    misses = "; ".join(f"{k}: it should {vr.CRITERIA[k].replace('says', 'say', 1)}" for k in row["missing"])
    words = (f"The {row['label']} view is unclear: it misses {', '.join(row['missing'])} "
             f"({'; '.join(vr.CRITERIA[k] for k in row['missing'])}).")
    from kernel import assistant_ops

    prop = assistant_ops.proposal(factory, "report_feedback", {"words": words[:600]}, persona=persona, project=None,
                                  summary=f"{row['label']}: unclear")
    text = (f"{row['label']} meets {row['score']} of 7 clarity criteria. Missing: {misses}. Next step: "
            f"{vr.fix(row)} Confirm below to file it as feedback for Rihmasto, signed, so its fix is tracked to the "
            "commit; or open the view.")
    return _out(text, route, [prop] if prop else [])


def _which(factory: Any, persona: str) -> dict:
    rows = [r for r in vr.score() if r["missing"]]
    if not rows:
        return _out("Every view meets all seven clarity criteria.", "#/insights", [])
    lines = [f"- {r['label']}: {r['score']}/7, next: {vr.fix(r)}" for r in rows[:SHOWN]]
    more = f"\n({len(rows) - SHOWN} more: `python tools/view_rubric.py` lists them all.)" if len(rows) > SHOWN else ""
    return _out(f"{len(rows)} views miss one or more of the seven clarity criteria, least clear first:\n"
                + "\n".join(lines) + more + "\nAsk \"how clear is the <name> view?\" for one, and file it as feedback "
                "from there.", "#/insights", [])


def _out(text: str, route: str, propose: list[Any]) -> dict:
    return {"answer": text, "navigate": {"route": route, "control": "view_clarity"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there"}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["view_clarity"]}


__all__ = ["answer"]
