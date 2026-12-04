"""Ask Rihma's role views by rule (FR-ROL1-AC-4): the same answers as Priorities and Product, from the records.

On a project's page:

- "what should I do first?" ("what is urgent and important?", "my priorities", "Eisenhower"): the persona's Do now
  from the matrix (kernel/eisenhower.py), each with why, then what to schedule; each step opens the thing itself;
  Take me there opens Priorities;
- "how are we doing against our goals?" ("goal roll-up", "progress against the goals"): each goal with its criteria
  verified, claimed, failing or not measured (kernel/product_view.py), what waits on the product owner as next steps;
  Take me there opens Product;
- "suggest links" ("which epic does R-3 belong to?"): each suggested link with its confidence and why, and the
  ``link_epic`` proposals a business owner or product owner confirms, signed (kernel/link_suggest.py).

It writes nothing; the route behind each proposal checks everything again. "What should I do here?" stays Start
here's (kernel/start_here_chat.py).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import eisenhower, link_suggest, product_view

FIRST = re.compile(r"\bwhat (?:should|do|must) (?:i|we) (?:do|work on|tackle|start with|pick up) first\b|"
                   r"\bwhat(?:'s| is) (?:both )?urgent and important\b|\b(?:my|our) priorities\b|\beisenhower\b|"
                   r"\bpriority matrix\b|\bwhat (?:should|do) i do now first\b", re.I)
GOALS = re.compile(r"\b(?:against|towards?|on) (?:our|the|its) goals?\b|\bgoals? roll[- ]?up\b|"
                   r"\bproduct (?:view|roll[- ]?up)\b|\bhow (?:are we|is it) doing\b.{0,30}\bgoals?\b", re.I)
LINKS = re.compile(r"\bsuggest(?:ed)? (?:epic )?links?\b|\blink suggestions?\b|\bwhich epic (?:does|do|should)\b",
                   re.I)
NAMED = re.compile(r"\bR-\d{1,6}\b")
SHOWN = 5


def _out(text: str, pid: str, view: str, control: str, *, steps: list[dict[str, Any]] | None = None,
         propose: list[dict[str, Any]] | None = None, match: str = "roles") -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/{view}", "control": control}, "steps": steps or [],
            "propose": propose or [], "dropped": [], "sources": [], "by": "rule", "matches": [match]}


def _step(text: str, route: str) -> dict[str, Any]:
    return {"text": text, "action": "navigate", "route": route}


def first_answer(project: Any, persona: str) -> dict[str, Any]:
    m = eisenhower.matrix(project, persona)
    who = persona.replace("_", " ")
    do, plan = m["quadrants"]["do"], m["quadrants"]["schedule"]
    c = m["counts"]
    tally = (f"{c['do']} to do now, {c['schedule']} to schedule, {c['delegate']} to delegate, {c['drop']} to drop"
             + (f", {c['not_measured']} not measured (no date and nothing they block)" if c["not_measured"] else ""))
    if not m["measured"]:
        return _out(f"Nothing is open on this project for a {who}: {m['why']}. {m['how'].capitalize()}.",
                    project.pid, "priorities", "matrix_view")
    if do:
        head = (f"As {who}, do these first: " + "; ".join(f"{it['title']} ({it['why']})" for it in do[:SHOWN]) + ".")
    elif plan:
        head = f"Nothing is both urgent and important for a {who} now. Next to schedule: {plan[0]['title']} " \
               f"({plan[0]['why']})."
    else:
        head = f"Nothing urgent or important waits on a {who} now."
    steps = [_step(f"Open {it['title']}: {it['why']}.", it["route"]) for it in (do or plan)[:SHOWN]]
    steps.append(_step("Open Priorities to see the four quadrants and switch persona (Take me there opens it).",
                       f"#/p/{project.pid}/priorities"))
    return _out(f"{head} In all: {tally}.", project.pid, "priorities", "matrix_view", steps=steps,
                match="matrix_view")


def _said(g: dict[str, Any]) -> str:
    if not g["measured"]:
        return f"{g['text']}: not measured ({g['why']})"
    parts = [f"{n} {s.replace('_', ' ')}" for s, n in g["counts"].items() if n]
    return f"{g['text']}: {', '.join(parts)} of {g['total']} criteria"


def goals_answer(project: Any) -> dict[str, Any]:
    pv = product_view.product(project)
    goals = [g for g in pv["goals"] if g["epics"] or g["source"] == "canon"]
    text = "Against the goals: " + "; ".join(_said(g) for g in goals) + "."
    if pv["unlinked"]:
        text += f" {len(pv['unlinked'])} requirement(s) serve no goal yet (under no epic)."
    if pv["backlog"]:
        top = pv["backlog"][0]
        text += f" First in the backlog: {top['id']} ({top['state'].replace('_', ' ')})."
    steps = [_step(w["what"][0].upper() + w["what"][1:] + ".", w["route"]) for w in pv["waits"][:SHOWN]]
    steps.append(_step("Open Product to see each goal, epic and requirement (Take me there opens it).",
                       f"#/p/{project.pid}/product"))
    return _out(text, project.pid, "product", "product_view", steps=steps, match="product_view")


def links_answer(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    from kernel.assistant_ops import proposal

    s = link_suggest.suggest(project)
    named = set(NAMED.findall(question))
    if named:      # "which epic does R-2 belong to?": that one only
        s["suggestions"] = [x for x in s["suggestions"]
                            if x["item"]["id"] in named or x["item"]["requirement"] in named]
    if not s["measured"]:
        return _out(f"No link to suggest: {s['why']}; {s['how']}.", project.pid, "product", "link_suggest_accept")
    if not s["suggestions"]:
        said = (f"No epic shares a code or enough words with {', '.join(sorted(named))} to suggest one: link it "
                "yourself on the Board (Link requirements)." if named else
                "Every requirement and own item is under an epic, or none is close enough to one to suggest.")
        return _out(said, project.pid, "product", "link_suggest_accept")
    may = persona in s["deciders"]
    props = []
    for x in s["suggestions"][:SHOWN]:
        if may and x["propose"]:
            made = proposal(factory, "link_epic", dict(x["propose"]["args"]), persona=persona, project=project,
                            summary=f"Put {x['item']['requirement']} under {x['epic']}")
            props += [made] if made else []
    said = "; ".join(f"{x['item']['id']} under {x['epic']} ({x['confidence']}: {x['why']})"
                     for x in s["suggestions"][:SHOWN])
    tail = (" Confirm each link below: it is signed with your name." if props else
            " A business owner or product owner confirms them." if not may else "")
    return _out(f"Suggested links: {said}.{tail}", project.pid, "product", "link_suggest_accept", propose=props,
                match="link_suggest_accept")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer, or None when the question is none of these or no project is open."""
    if project is None or project.pid.startswith("_"):
        return None
    if LINKS.search(question):
        return links_answer(factory, project, persona, question)
    if GOALS.search(question):
        return goals_answer(project)
    if FIRST.search(question):
        return first_answer(project, persona)
    return None


__all__ = ["answer"]
