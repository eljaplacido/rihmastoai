"""Ask Rihma on what Rihmasto understood, for the asker's role (FR-ASK1-AC-41): "what have you captured", "what do you
know about this project", "summarise this for me", "what did Rihmasto understand".

The persona picks the lens (kernel/understanding_roles.py ``lens_for``): developer and ai_architect read it as a
developer, it, compliance and operations as risk, business_owner, product_owner and stakeholder as the business.

- In a project: what Rihmasto understood (kernel/understanding.py) and that persona's lens with its next steps as
  proposals; each "not understood yet" gap becomes a step (Correct or add to it). Compliance before an assessment
  says "not assessed yet" and proposes running it, never "0 findings".
- With no project: one line per live project (at most ``MAX``) in the persona's lens, with its biggest gap and its
  route; the first is Take me there.

``summary(factory, persona)`` is the same across projects for the Projects page's card (cockpit/understood_routes.py).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import understanding, understanding_roles

MAX = 8
ASK = re.compile(r"\b(?:what have you captured|what did (?:you|rihmasto|rihma) (?:understand|learn)|"
                 r"what do you know about|summari[sz]e (?:this|it|the project|my projects|everything)(?: for me)?|"
                 r"what (?:is|was) understood|what rihmasto understood|what you understood)\b", re.IGNORECASE)


def asks(question: str) -> bool:
    return bool(ASK.search(question or "")) or understanding.asks(question)


def _gap_of(project: Any, lens: str) -> tuple[str, str]:
    """A project's biggest gap in the lens, and the route that closes it."""
    u = understanding.take(project)
    pid = project.pid
    if u is None:
        return "nothing was read of it yet (not adopted from code)", f"#/p/{pid}/overview"
    L = understanding.lenses(project, u)
    if lens == "risk":
        c = L["compliance"]
        if not c["assessed"]:
            return "not assessed yet", f"#/p/{pid}/assessment"
        top = (c["security"] or c["compliance"] or c["privacy"] or [None])[0]
        return (f"top finding {top}" if top else "no security, compliance or privacy finding by rule"), \
            f"#/p/{pid}/assessment"
    if lens == "biz":
        b = L["business"]
        if not b["goal"]:
            return "no business goal set", f"#/p/{pid}/overview"
        imp = b.get("impact_measured") or {}
        return f"toward its goal: {imp.get('verdict') or 'not measured'}", f"#/p/{pid}/track"
    d = L["developer"]
    gaps = u.get("not_understood") or []
    if gaps:
        return f"not understood yet: {gaps[0]}", f"#/p/{pid}/overview"
    return f"next: {(d.get('next') or ['nothing waits'])[0]}", f"#/p/{pid}/overview"


def summary(factory: Any, persona: str) -> dict[str, Any]:
    """Every live project in the persona's lens, its biggest gap and route, the ones with a gap first."""
    from kernel.learn import FACTORY_PID

    lens = understanding_roles.lens_for(persona)
    rows = []
    for p in factory.projects():
        if p.pid == FACTORY_PID:
            continue
        try:
            gap, route = _gap_of(p, lens)
        except Exception as exc:  # noqa: BLE001 - one unreadable project is said, never takes the list down
            gap, route = f"could not be read ({type(exc).__name__})", f"#/p/{p.pid}/overview"
        rows.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "gap": gap, "route": route,
                     "understood": understanding.take(p) is not None})
    rows.sort(key=lambda r: (not r["understood"], r["title"].lower()))
    return {"persona": persona, "lens": lens, "lens_word": understanding_roles.LENS_WORD[lens],
            "projects": rows[:MAX], "more": max(0, len(rows) - MAX), "total": len(rows)}


def _across(factory: Any, persona: str) -> dict[str, Any]:
    got = summary(factory, persona)
    if not got["projects"]:
        return {"answer": "Rihmasto has captured no project yet: adopt one from its folder or repository and Rihma "
                          "reads what it is, its tests, its risks and its goal.",
                "navigate": {"route": "#/projects", "control": "adopt_project"}, "propose": [], "dropped": [],
                "sources": [], "by": "rule", "matches": ["understood_all"], "understood_all": got}
    lines = [f"{r['title']}: {r['gap']}" for r in got["projects"]]
    first = got["projects"][0]
    more = f" And {got['more']} more on the Projects page." if got["more"] else ""
    return {"answer": f"What Rihmasto understood, {got['lens_word']}, per project: " + "; ".join(lines) + "." + more,
            "navigate": {"route": first["route"], "control": None}, "propose": [], "dropped": [], "sources": [],
            "by": "rule", "matches": ["understood_all"], "understood_all": got}


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """The persona's view of what Rihmasto understood, in a project or across them; None for another question."""
    from kernel.learn import FACTORY_PID

    if not asks(question):
        return None
    if project is None or project.pid == FACTORY_PID:
        return _across(factory, persona) if factory is not None else None
    known = understanding.answer(project)
    lens = understanding_roles.answer(project, persona, factory)
    if lens is None:
        return known
    if known is None:
        return lens
    return lens | {"answer": known["answer"] + "\n" + lens["answer"]}
