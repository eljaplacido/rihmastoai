"""Ask Rihma about the Review (FR-REV2-AC-3, CO-15), by rule from kernel/review.py: guide, don't describe.

- "what changed since I last looked?", "since my last review?", "what got worse?": the review's headline, the
  scorecard's areas that moved (kernel/review_scorecard.py, worst first, not measured never said as failed) and what
  waits on the person, with the next step: open the worst move's evidence, then **Mark it seen** (``review_done``);
- "mark the review done", "mark my review done", "I reviewed everything": the Review's own act, ``review_done``
  (POST /api/review/done, with the project in a project and nothing outside one), never a task's Mark done.

Anything else returns None. The answer needs to know who asks (the person whose review it is).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _out  # an answer with Take me there (the same shape)
from kernel.decide_chat import (
    _scope as _here,  # the project open, not Rihmasto's own records
)

DONE = re.compile(
    r"\b(mark|set|record)\b.{0,20}\b(the |my |this |our )?review\b.{0,30}\b(done|seen|finished|complete|reviewed)\b|"
    r"\bi(?:'ve| have)? reviewed (everything|it all|all of it|all)\b|"
    r"^\s*(?:the |my |this |our )?review (?:is )?done[.!]?\s*$|"
    r"^\s*katselmointi (?:on )?tehty[.!]?\s*$", re.I)
SINCE = re.compile(r"\b(what|anything) (has )?(changed|happened|moved|is new|got worse)\b.{0,40}\bsince\b.{0,20}"
                   r"\b(i|we) (last )?(looked|checked|reviewed)\b|\bsince (my|our|the) last (review|look)\b|"
                   r"\bwhat got worse\b|\bsince (i|we) last (looked|checked)\b|\bmitä on muuttunut\b", re.I)
SHOWN = 3


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/review" if project is not None and not project.pid.startswith("_") else "#/review"


def _done(factory: Any, project: Any, persona: str, said: str) -> dict[str, Any] | None:
    from kernel import assistant_ops

    here = _here(project)
    args = {"project": here.pid} if here is not None else {}
    where = f" for {here.meta.get('title') or here.pid}" if here is not None else " across your projects"
    prop = assistant_ops.proposal(factory, "review_done", args, persona=persona, project=here,
                                  summary="Mark the review done" + where)
    return _out(said + (" Confirm below: your next review starts from now." if prop else ""), _route(here),
                "mark_all_reviewed", [prop] if prop else [], here.pid if here is not None else None)


def _said(r: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """The review in words (headline, the areas that moved, what waits) and the worst move with its evidence."""
    m = r.get("scorecard_moves") or {}
    top = list(m.get("rows") or [])[:SHOWN]
    moved = "; ".join(f"{x['title']} {x['area_label'].lower()}: {x['was_word']} to {x['now_word']}" for x in top)
    waits = r["counts"].get("waiting", 0)
    text = (f"{r['headline']} (since {str(r['since'])[:16].replace('T', ' ')}). {m.get('said', '')}"
            + (f" {moved}." if moved else "") + (f" {waits} wait on you." if waits else ""))
    worst = next((x for x in top if x["direction"] in ("worse", "new_problem") and x.get("evidence_href")), None)
    if worst is not None:
        text += f" Next: open {worst['title']}'s {worst['area_label'].lower()}, then mark the review seen."
    return text, worst


def since_answer(factory: Any, project: Any, persona: str, person: str | None) -> dict[str, Any]:
    from kernel import review

    here = _here(project)
    pid = here.pid if here is not None else None
    if not person:
        return _out("Your review starts where you last marked it seen: name yourself in the person chip, then ask "
                    "again.", _route(here), "review_scorecard", [], pid)
    text, worst = _said(review.review(factory, person=person, persona=persona, project=pid, diffs=False))
    out = _done(factory, project, persona, text) or _out(text, _route(here), "review_scorecard", [], pid)
    if worst is not None:
        out["propose"] = [{"action": "open", "args": {"route": worst["evidence_href"]},
                           "why": f"Open {worst['title']}: {worst['area_label']}", "project": worst["project"]},
                          *[p for p in out["propose"] if p.get("action") != "open"]]
    out["navigate"] = {"route": _route(here), "control": "review_scorecard"}
    out["matches"] = ["review_scorecard"]
    return out


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None
           ) -> dict[str, Any] | None:
    q = str(question or "")
    if DONE.search(q):
        return _done(factory, project, persona, "That is the Review's own act: everything up to now is marked seen, "
                                                "signed with your name.")
    if SINCE.search(q) and not (re.search(r"\bagents?\b", q, re.I) and re.search(r"\bship(?:ped)?\b", q, re.I)):
        return since_answer(factory, project, persona, person)
    return None


def chain(factory: Any, question: str, project: Any, persona: str, person: str | None = None
          ) -> dict[str, Any] | None:
    """This group's answerers in their slot of the chain (kernel/assistant_chain.py), in order: the review since the
    person last looked and its done act, the stores against their budgets, what a chart means."""
    from kernel import chart_impact, store_budgets_chat

    return (answer(factory, question, project, persona, person)
            or store_budgets_chat.answer(factory, question, project, persona)
            or chart_impact.answer(factory, question, project, persona))


__all__ = ["answer", "chain", "since_answer"]
