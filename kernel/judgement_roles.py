"""Producer, judges and decider of one decision card (FR-JDG1; kernel/judgement.py: Producer = Agents, Judge = Lenses,
Decider = Roles).

``pjd(project, card)`` says, from the records only:

- **producer**: who made the work the card asks about: the agent, run, cell or task its refs name, else the person
  who filed it (its payload), else the record that opened it (the ledger's ``card_opened``);
- **judges**: the signed endorsements on it (person, persona, viewpoint, verdict; kernel/quorum.py), the viewpoints
  its words touch and which of them no one has weighed in from yet (kernel/judgement.py ``analyze_item``);
- **decider**: the decision's person and persona once decided, else "waiting on" the personas that may decide it.

Working alone (kernel/teams.py ``is_solo``) it says no approvals are needed from others: the person decides, and a
viewpoint is a check of their own, never a gate. ``open_pjd(project)`` is the same for every open card. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import judgement, quorum
from kernel.canon import Canon, deciders_of

PRODUCER_REFS = ("agent", "run", "cell", "task", "automation", "source")
SOLO = "You work alone here: no approval from anyone else is needed; a viewpoint is a check of your own, not a gate."


def _producer(project: Any, card: dict[str, Any]) -> dict[str, Any]:
    refs = card.get("refs") or {}
    raw = card.get("payload")
    payload: dict[str, Any] = raw if isinstance(raw, dict) else {}
    for key in PRODUCER_REFS:
        found = refs.get(key) or payload.get(key)
        if found:
            return {"kind": key, "id": str(found), "said": f"{key} {found}"}
    person = payload.get("person") or card.get("opened_by")
    if person:
        return {"kind": "person", "id": str(person), "said": f"filed by {person}"}
    for r in project.ledger().of_kind("card_opened"):
        pl = r["event"]["payload"]
        if pl.get("id") == card["id"]:
            by = pl.get("person") or r["event"].get("actor") or "Rihmasto"
            return {"kind": "record", "id": str(by), "said": f"opened by {by}"}
    return {"kind": "unknown", "id": None, "said": "not recorded who produced it"}


def _judges(project: Any, card: dict[str, Any]) -> dict[str, Any]:
    st = quorum.status(project, card["id"])
    text = f"{card.get('title') or ''}\n{card.get('body') or ''}"
    raw = card.get("payload")
    payload: dict[str, Any] = raw if isinstance(raw, dict) else {}
    if payload.get("text"):
        text += f"\n{payload['text']}"
    covered = [str(r.get("lens")) for r in st["endorsements"] if r.get("lens")]
    seen = judgement.analyze_item(text, covered_lenses=covered)
    return {"endorsements": [{k: r.get(k) for k in ("person", "persona", "lens", "verdict", "at")}
                             for r in st["endorsements"]],
            "touched": [x["id"] for x in seen["touched"]], "missing": [x["id"] for x in seen["missing"]],
            "missing_labels": [x["label"] for x in seen["missing"]], "summary": st["summary"],
            "satisfied": st["satisfied"],
            "viewpoints": [{"id": x["id"], "label": x["label"], "question": x["question"],   # who judges each
                            "personas": list(x["personas"])} for x in judgement.LENSES]}


def _decider(card: dict[str, Any]) -> dict[str, Any]:
    d = card.get("decision")
    if isinstance(d, dict) and d.get("person"):
        role = str(d.get("persona") or "").replace("_", " ")
        return {"state": "decided", "person": d.get("person"), "persona": d.get("persona"),
                "verdict": d.get("verdict"), "said": f"{d.get('person')} as {role}: {d.get('verdict')}"}
    who = list(deciders_of(card))
    return {"state": "waiting", "personas": who,
            "said": "waiting on " + " or ".join(w.replace("_", " ") for w in who[:3])}


def pjd(project: Any, card: str | dict[str, Any]) -> dict[str, Any]:
    """The card's producer, judges and decider, in words and as records; KeyError when there is no such card."""
    from kernel import teams

    c = card if isinstance(card, dict) else Canon(project).get_card(str(card).upper())
    solo = teams.is_solo(project.factory)
    out = {"project": project.pid, "card": c["id"], "title": str(c.get("title") or "")[:160], "state": c.get("state"),
           "producer": _producer(project, c), "judges": _judges(project, c), "decider": _decider(c), "solo": solo}
    j = out["judges"]
    missing = (" · missing: " + ", ".join(j["missing_labels"])) if j["missing_labels"] else ""
    ne = len(j["endorsements"])
    out["line"] = (f"Producer: {out['producer']['said']} · Judges: {ne} endorsement{'s' * (ne != 1)}{missing} · "
                   f"Decider: {out['decider']['said']}")
    if solo:
        out["line"] += f". {SOLO}"
    return out


def open_pjd(project: Any, limit: int = 25) -> list[dict[str, Any]]:
    """``pjd`` of each open card of the project, newest first."""
    cards = Canon(project).cards(state="open")
    return [pjd(project, c) for c in list(reversed(cards))[:limit]]


__all__ = ["SOLO", "open_pjd", "pjd"]
