"""Ask Rihma about judgement by rule (FR-JDG1): producer, judges and decider, guided from the records.

- "are we rubber-stamping?", "judgement quality", "decision quality": the decisions' judgement in numbers (how many
  revised or rejected, how many approved in under a minute without a note; kernel/judgement.py ``quality_metrics``)
  and the open decisions that miss a viewpoint, with the next step: spot-check on Decide, or ask that viewpoint;
- "which viewpoints are missing (on C-12)?": the card's (or every open card's) viewpoints touched and not heard;
- "who produced / judged / decided C-12?": its producer, judges and decider (kernel/judgement_roles.py ``pjd``);
- "invite security to C-12", "endorse C-12 as security": a signed endorsement from that viewpoint proposed
  (``endorse_card``, POST /api/projects/<pid>/cards/<card>/endorse) when the asker's persona holds that viewpoint;
  else whose viewpoint it is, and Take me there opens the card on Decide to ask them.

Persona-aware: a viewpoint is proposed only to a persona that judges from it. Working alone, the answer says no
approval from anyone else is needed. Anything else returns None. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import judgement
from kernel.work_structures import plural

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "endorse_card": ("Endorse a decision from a viewpoint", "POST", "/api/projects/{pid}/cards/{card}/endorse",
                     ("card", "lens"), ("lens", "verdict", "note"), "quorum_endorse"),
}
CARD = re.compile(r"\b(C-\d{1,6})\b", re.I)
QUALITY = re.compile(r"\b(rubber[- ]?stamp\w*|judge?ment quality|decision quality|quality of (our |my )?decisions|"
                     r"are we (really )?(judging|deciding)|are (our|my) approvals real)\b", re.I)
MISSING = re.compile(r"\b(which|what) (viewpoints?|lenses|perspectives?) (are |is )?(missing|not heard|left out)|"
                     r"missing (viewpoints?|lenses)|(viewpoints?|lenses) (are |is )?missing\b", re.I)
WHO = re.compile(r"\bwho (produced|made|judged|decided|approved|endorsed)\b|\bproducer,? judges?\b|"
                 r"\bproducer[ /]+judge", re.I)
INVITE = re.compile(r"\b(invite|ask|pull in|bring in|endorse\s+C-\d+\s+as|endorse as)\s+(the\s+)?(?P<lens>"
                    r"customer|business|data|security|legal|ethics|operations|architecture)\b", re.I)
LENS_WORDS = {"ethics": "legal"}
SHOWN = 4


def _out(text: str, route: str, propose: list[dict[str, Any]], pid: str | None,
         control: str = "judgement_card") -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["judgement"]}


def _card(factory: Any, project: Any, question: str) -> tuple[Any, dict[str, Any] | None]:
    """The card the question names (C-12), on the open project or the first project that has it."""
    from kernel.canon import Canon

    m = CARD.search(question)
    if not m:
        return project, None
    cid = m.group(1).upper()
    for p in ([project] if project is not None else []) + [x for x in factory.projects() if not x.pid.startswith("_")]:
        try:
            return p, Canon(p).get_card(cid)
        except (KeyError, OSError, ValueError):
            continue
    return project, None


def _viewpoint(lens: str) -> dict[str, Any]:
    return next(x for x in judgement.LENSES if x["id"] == lens)


def quality_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """The decisions' judgement in numbers and the open decisions that miss a viewpoint, with the next step."""
    s = judgement.summary(factory, project)
    q = s["quality"]
    lines = [q["headline"], q["recommendation"]]
    gaps = [o for o in s["open_lenses"] if o["missing"]]
    if gaps:
        lines.append(f"{plural(len(gaps), 'open decision')} miss a viewpoint:")
        lines += [f"- {o['project_title']} {o['card']}: {o['title']} (missing: "
                  f"{', '.join(m['label'] for m in o['missing'])})" for o in gaps[:SHOWN]]
        lines.append(f"Next: ask the missing viewpoint on {gaps[0]['card']} (\"invite "
                     f"{gaps[0]['missing'][0]['id']} to {gaps[0]['card']}\"), or spot-check the fast approvals on "
                     "Decide.")
    elif q["measured"]:
        lines.append("Next: spot-check the fast approvals on Decide." if q["risk"] != "healthy" else
                     "Next: nothing to act on; keep separating routine sign-offs from judgement calls.")
    pid = project.pid if project is not None else None
    route = f"#/p/{pid}/insights?lens=compliance" if pid else "#/insights?lens=compliance"
    return _out("\n".join(lines), route, [], pid)


def card_answer(factory: Any, project: Any, card: dict[str, Any], persona: str) -> dict[str, Any]:
    """One card's producer, judges and decider, and its missing viewpoints with the asker's next step."""
    from kernel import judgement_roles

    got = judgement_roles.pjd(project, card)
    j = got["judges"]
    lines = [f"{card['id']} ({got['title']}): {got['line']}"]
    mine = [m for m in j["missing"] if persona in _viewpoint(m)["personas"]]
    propose = [p for p in (_endorse(factory, project, card["id"], m, persona) for m in mine[:1]) if p]
    if mine:
        lines.append(f"Next: you judge from the {_viewpoint(mine[0])['label']} viewpoint: "
                     f"{_viewpoint(mine[0])['question']} Confirm below to endorse it, signed.")
    elif j["missing"]:
        whose = _viewpoint(j["missing"][0])
        lines.append(f"Next: the {whose['label']} viewpoint is for " + " or ".join(
            p.replace("_", " ") for p in whose["personas"]) + ": ask one of them on Decide, or switch persona.")
    return _out("\n".join(lines), f"#/p/{project.pid}/inbox?card={card['id']}", propose, project.pid,
                control="quorum_endorse")


def _endorse(factory: Any, project: Any, cid: str, lens: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops

    view = _viewpoint(lens)
    return assistant_ops.proposal(factory, "endorse_card", {"card": cid, "lens": lens, "verdict": "approve",
                                                            "note": "from Ask Rihma"},
                                  persona=persona, project=project,
                                  summary=f"Endorse {cid} from the {view['label']} viewpoint")


def invite_answer(factory: Any, project: Any, card: dict[str, Any], lens: str, persona: str) -> dict[str, Any]:
    """'invite security to C-12': the endorsement proposed when the asker judges from it, else whose it is."""
    view = _viewpoint(lens)
    route = f"#/p/{project.pid}/inbox?card={card['id']}"
    if card.get("state") != "open":
        return _out(f"{card['id']} is {card.get('state')}: its decision stands, and no viewpoint is asked now.",
                    route, [], project.pid, control="quorum_endorse")
    if persona in view["personas"]:
        p = _endorse(factory, project, card["id"], lens, persona)
        return _out(f"{view['label']} asks: {view['question']} Confirm and your endorsement of {card['id']} from "
                    "that viewpoint is signed with your name.", route, [p] if p else [], project.pid,
                    control="quorum_endorse")
    who = " or ".join(x.replace("_", " ") for x in view["personas"])
    return _out(f"The {view['label']} viewpoint on {card['id']} is for {who}: ask one of them (Take me there opens "
                "the card on Decide, with Ask another viewpoint), or switch persona if you hold one.", route, [],
                project.pid, control="quorum_endorse")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Judgement's answer to the question, or None when it is not this area's."""
    from kernel import insights_chat

    q = str(question or "")
    if insights_chat.card_of(q):           # a lens card's own question is the card's answer
        return None
    here, card = _card(factory, project, q)
    if card is not None and here is not None:
        m = INVITE.search(q)
        if m:
            lens = m.group("lens").lower()
            return invite_answer(factory, here, card, LENS_WORDS.get(lens, lens), persona)
        if WHO.search(q) or MISSING.search(q):
            return card_answer(factory, here, card, persona)
    if QUALITY.search(q) or MISSING.search(q):
        return quality_answer(factory, project if project is not None and not project.pid.startswith("_") else None,
                              persona)
    return None


__all__ = ["OPS", "answer", "card_answer", "invite_answer", "quality_answer"]
