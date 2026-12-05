"""Ask Rihma is never clueless (FR-ASK1-AC-40): a question nothing matched, with no project open or with the model
failing, still gets what Rihma can answer, the nearest real next step and a way on.

``answer(factory, question, persona, near)`` gives:

1. what Rihma can answer across projects (kernel/ask_records.py ``CAN_ACROSS``);
2. the nearest real next step from the records (``ask_records_across._again`` on "what should I do next?": the cards
   waiting, a project that needs something, Start here);
3. up to three suggested questions built only from what is really there ("What waits on me?" only when a card waits,
   "Which project needs what?" only with a project);
4. ``navigate`` always set: the step's place, the view the words came near, else the Projects page.

By rule, never "could not match"; with a failing model, kernel/assistant.py ``_fallback`` adds its note.
"""

from __future__ import annotations

from typing import Any

from kernel.ask_records import CAN_ACROSS

NO_PROJECT = ("No project is here yet, so there is nothing of a project's to answer from. Adopt a project from its "
              "folder or repository, or start one from an idea: Rihma then answers from its records.")


def _waiting(factory: Any) -> int:
    from kernel.canon import Canon

    n = 0
    for p in factory.projects():
        try:
            n += len(Canon(p).cards(state="open"))
        except (OSError, ValueError, KeyError):
            continue
    return n


def suggestions(factory: Any) -> list[str]:
    """Questions Rihma can answer from what is really there, at most three."""
    from kernel.learn import FACTORY_PID

    if factory is None:
        return []
    projects = [p for p in factory.projects() if p.pid != FACTORY_PID]
    out = []
    if _waiting(factory):
        out.append("What waits on me?")
    if projects:
        out += ["Which project needs what?", f"Is {projects[0].meta.get('title') or projects[0].pid} ready?"]
    else:
        out.append("How do I adopt a project?")
    return out[:3]


def _lead(factory: Any, persona: str, projects: list[Any]) -> dict[str, Any] | None:
    """The nearest real next step from the records, across projects; None with no project or nothing readable."""
    if not projects:
        return None
    from kernel.ask_records_across import _again

    try:
        return _again(factory, persona, "what should I do next?")
    except (OSError, ValueError, KeyError, LookupError):
        return None


def _nav(lead: dict[str, Any] | None, near: dict[str, Any] | None, factory: Any, projects: list[Any]) -> dict[str, Any]:
    """Take me there: the step's place, else the nearest view by its words, else Projects (adopt one when none)."""
    nav = (lead or {}).get("navigate")
    if (not nav or not nav.get("route")) and near and near.get("route"):
        nav = {"route": near["route"], "control": None}
    if nav and nav.get("route"):
        return nav
    return {"route": "#/projects", "control": None if projects or factory is None else "adopt_project"}


def answer(factory: Any, question: str, persona: str | None, near: dict[str, Any] | None = None) -> dict[str, Any]:
    """What Rihma can answer, the nearest real step and suggested questions, with Take me there always set."""
    from kernel.learn import FACTORY_PID

    projects = [p for p in factory.projects() if p.pid != FACTORY_PID] if factory is not None else []
    lead = _lead(factory, persona or "developer", projects)
    asks = suggestions(factory)
    step = f" Next: {lead['answer']}" if lead and lead.get("answer") else (
        f" {NO_PROJECT}" if factory is not None and not projects else "")
    there = (f" The {near['label']} view is the nearest place to your words: Take me there."
             if near and near.get("kind") == "view" and near.get("label") else "")
    text = (f"Nothing in the records matched that directly. Across projects I can answer from the records: "
            f"{CAN_ACROSS}.{step}{there}" + (" Try: " + "; ".join(asks) if asks else ""))
    return {"answer": text, "navigate": _nav(lead, near, factory, projects), "propose": [], "dropped": [],
            "sources": [], "by": "rule", "matches": [], "no_record": True, "suggest": asks}
