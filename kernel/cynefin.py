"""Cynefin as advice only, measured in shadow (FR-CYN1).

``propose(project)`` classifies the project's problem by rule as clear, complicated, complex, chaotic or disorder,
from what the records say: an open incident (chaotic), how many questions are open and assumptions unconfirmed, how
new the work is (a project from an idea against one adopted with its code and tests), whether a contract with
tested criteria exists, and the words of its idea or intent. Each proposal carries its reasons and the posture that
fits it (sense-categorise-respond, sense-analyse-respond, probe-sense-respond, act-sense-respond, or split it up).

It never routes, gates or blocks: nothing reads it to decide what runs. A person may confirm or change it
(``confirm``: signed by person and persona, ledgered as ``cynefin_confirmed`` with the proposal, the choice and
whether they agreed); no card asks for it (proportional governance). The shadow measure is the agreement between
proposals and confirmations, "not measured" until ``ENOUGH`` confirmations exist across projects. Reading
(``view``) never writes.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.canon import DecisionRefused

DOMAINS = ("clear", "complicated", "complex", "chaotic", "disorder")
POSTURE = {"clear": "sense, categorise, respond: apply the known practice and keep it routine",
           "complicated": "sense, analyse, respond: experts and analysis first, then the plan",
           "complex": "probe, sense, respond: small safe-to-fail experiments, then amplify what works",
           "chaotic": "act, sense, respond: stabilise first (the open incident), then look for patterns",
           "disorder": "not yet known which: split it into parts and place each part"}
EVENT = "cynefin_confirmed"
ENOUGH = 5
CONFIRMERS = ("developer", "ai_architect", "product_owner", "business_owner", "it", "operations")
NEW_WORDS = re.compile(r"\b(?:new|novel|experiment\w*|explor\w*|prototype|research|unknown|try|pilot|first)\b", re.I)
KNOWN_WORDS = re.compile(r"\b(?:fix|upgrade|migrat\w*|maintain\w*|routine|patch|bump|rename|refactor)\b", re.I)


def _facts(project: Any) -> dict[str, Any]:
    from kernel.canon import Canon

    c = Canon(project)
    words = " ".join(str(project.meta.get(k) or "") for k in ("idea", "intent", "title", "goal"))
    contract = project.read("contract.json") or {}
    try:
        from kernel import incidents as inc

        incidents = sum(1 for i in inc.incidents(project.factory, pid=project.pid) if i["state"] not in inc.DONE)
    except (OSError, ValueError, KeyError):
        incidents = 0
    return {"questions": len(c.questions("open")), "assumptions": len(c.assumptions("open")),
            "adopted": project.path("adopted.json").exists(), "contract": bool(contract.get("requirements")),
            "criteria": sum(len(r.get("acceptance") or []) for r in contract.get("requirements") or []),
            "incidents": incidents, "new_words": bool(NEW_WORDS.search(words)),
            "known_words": bool(KNOWN_WORDS.search(words))}


def _known(f: dict[str, Any], open_: int) -> tuple[str, str] | None:
    """An adopted project or one with a contract: clear when little is open and its words are routine, else
    complicated; None for neither."""
    if f["adopted"] and f["contract"] and open_ <= 1 and (f["known_words"] or not f["new_words"]):
        return "clear", f"adopted with its code and a contract of {f['criteria']} criteria; little is open"
    if f["contract"] or f["adopted"]:
        shape = "a contract" if f["contract"] else "adopted code"
        return "complicated", f"known shape ({shape}) with questions an expert can answer"
    return None


def _n(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def classify(f: dict[str, Any]) -> tuple[str, list[str]]:
    """The domain the facts point to, with each reason that counted."""
    if f["incidents"]:
        return "chaotic", [f"{_n(f['incidents'], 'open incident')}: stabilise before anything else"]
    open_ = f["questions"] + f["assumptions"]
    reasons = [f"{_n(f['questions'], 'open question')}, {_n(f['assumptions'], 'unconfirmed assumption')}"]
    if f["new_words"] and f["known_words"]:
        return "disorder", reasons + ["its words say both new work and routine work"]
    if not f["adopted"] and (f["new_words"] or open_ >= 5):
        return "complex", reasons + ["new work from an idea" + (" with many unknowns" if open_ >= 5 else "")]
    known = _known(f, open_)
    if known is not None:
        return known[0], reasons + [known[1]]
    return "complex", reasons + ["no contract and no code yet: what works is learnt by trying"]


def _confirmed(project: Any) -> list[dict[str, Any]]:
    return [dict(r["event"]["payload"], at=r["event"].get("at"), seq=r.get("seq"))
            for r in project.ledger().of_kind(EVENT)]


def propose(project: Any) -> dict[str, Any]:
    domain, reasons = classify(_facts(project))
    return {"domain": domain, "reasons": reasons, "posture": POSTURE[domain], "by": "rule", "advisory": True}


def agreement(factory: Any) -> dict[str, Any]:
    """The shadow measure: how often a person kept the proposal, across projects; not measured until enough."""
    rows = [c for p in factory.projects() for c in _confirmed(p)]
    if len(rows) < ENOUGH:
        return {"measured": False, "confirmed": len(rows), "needed": ENOUGH,
                "why": f"{len(rows)} of {ENOUGH} confirmations needed before agreement is measured"}
    agreed = sum(1 for c in rows if c.get("agreed"))
    return {"measured": True, "confirmed": len(rows), "agreed": agreed, "share": round(agreed / len(rows), 3),
            "why": f"{agreed} of {len(rows)} confirmations kept the rule's proposal"}


def view(project: Any) -> dict[str, Any]:
    """The proposal, the last confirmation and the shadow measure. Reading only."""
    p = propose(project)
    kept = _confirmed(project)
    last = kept[-1] if kept else None
    return {"project": project.pid, "proposed": p, "confirmed": last, "domains": list(DOMAINS), "posture": POSTURE,
            "agreement": agreement(project.factory), "confirmers": list(CONFIRMERS),
            "note": "advice only: it never routes, gates or blocks work"}


def confirm(project: Any, domain: str, *, person: str, persona: str, note: str = "") -> dict[str, Any]:
    """A person keeps or changes the proposal: signed and ledgered, nothing else changes."""
    if domain not in DOMAINS:
        raise ValueError(f"unknown domain {domain!r}; one of {', '.join(DOMAINS)}")
    from kernel.people import is_person

    if not is_person(str(person or "")):
        raise DecisionRefused(f"refused: {person!r} is not a person; a confirmation is signed by a named person")
    if persona not in CONFIRMERS:
        raise DecisionRefused(f"refused: a {persona} does not confirm the kind of problem; "
                              f"{', '.join(CONFIRMERS)} do")
    p = propose(project)
    rec = {"proposed": p["domain"], "chosen": domain, "agreed": p["domain"] == domain, "reasons": p["reasons"],
           "person": person, "persona": persona, "note": str(note or "")[:300]}
    project.log(EVENT, rec)
    return {"confirmed": rec, "view": view(project)}
