"""Configurable N-of-M multi-lens approval quorums and separation of duties (inspired by OpenFab & DecisionFlow).

Ensures high-impact decisions are backed by real multi-person / multi-lens judgement rather than single-click
rubber-stamping:
- ``policy`` / ``set_policy`` configures required distinct approvers (1..5), no-self-approval, and whether
  touched judgement lenses must be covered before final approval.
- ``endorse`` records a signed endorsement from a named person wearing a specific lens (e.g. ``legal``,
  ``security``, ``data``, ``customer``) on an open card.
- ``status`` reports exact quorum progress, covered/missing lenses, and whether quorum is satisfied.
"""

from __future__ import annotations

from typing import Any

from kernel import judgement
from kernel.canon import CARD_VERDICTS, Canon, DecisionRefused
from kernel.people import is_person

FILE = "card_endorsements.json"
SETTERS = ("it", "business_owner", "compliance", "product_owner")
VALID_LENSES = frozenset(x["id"] for x in judgement.LENSES)
VERDICTS = ("approve", "object", "comment")


def policy(project: Any) -> dict[str, Any]:
    raw = project.meta.get("quorum") if isinstance(project.meta.get("quorum"), dict) else {}
    req = max(1, min(5, int(raw.get("required_approvals") or 1)))
    return {
        "required_approvals": req,
        "no_self_approval": bool(raw.get("no_self_approval", False)),
        "require_touched_lenses": bool(raw.get("require_touched_lenses", False)),
        "kinds": list(raw.get("kinds") or ["change", "enforcement", "road", "deploy_gate"]),
    }


def set_policy(project: Any, *, required_approvals: int = 1, no_self_approval: bool = False,
               require_touched_lenses: bool = False, person: str, persona: str,
               kinds: list[str] | None = None) -> dict[str, Any]:
    """Configure N-of-M quorum and separation-of-duties rules for a project."""
    if not is_person(person) or persona not in SETTERS:
        raise DecisionRefused(f"only {', '.join(SETTERS)} configure quorum rules")
    req = int(required_approvals)
    if req < 1 or req > 5:
        raise ValueError("required_approvals must be between 1 and 5")
    from kernel import decision_holds

    alone = req > 1 and decision_holds.solo(project)   # owner rule: working alone has no approvals (FR-QRM1)
    saved: dict[str, Any] = {"required_approvals": req, "no_self_approval": bool(no_self_approval),
             "require_touched_lenses": bool(require_touched_lenses)}
    if kinds:
        saved["kinds"] = [k for k in kinds if k in CARD_VERDICTS]
    project.update_meta(quorum=saved)
    project.log("quorum_policy_set", {**saved, "person": person, "persona": persona})
    if alone:       # kept for when a second person joins; until then every decision goes on as it does
        return saved | {"steps_aside": "working alone, the quorum steps aside: a decision has no second approver "
                                       "until a second person joins the team (Settings, Teams)"}
    return saved


def _read_all(project: Any) -> dict[str, list[dict[str, Any]]]:
    data = project.read(FILE, {})
    return data if isinstance(data, dict) else {}


def _proposer_of(card: dict[str, Any]) -> str:
    raw = card.get("payload")
    pl: dict[str, Any] = raw if isinstance(raw, dict) else {}
    return str(pl.get("person") or card.get("opened_by") or "").strip()


def _validate_endorse(project: Any, cid: str, person: str, lens_id: str, verdict: str) -> dict[str, Any]:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person")
    card = Canon(project).get_card(cid)
    if card.get("state") != "open":
        raise ValueError(f"{cid} is not open")
    if lens_id not in VALID_LENSES:
        raise ValueError(f"lens must be one of {', '.join(sorted(VALID_LENSES))}")
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    proposer = _proposer_of(card)
    same = bool(proposer and proposer.casefold() == person.strip().casefold())
    if verdict == "approve" and policy(project)["no_self_approval"] and same:
        raise DecisionRefused(f"separation of duties: {person} opened {cid} and cannot self-approve it")
    return card


def endorse(project: Any, card_id: str, *, person: str, persona: str, lens: str,
            verdict: str = "approve", note: str = "") -> dict[str, Any]:
    """Record a signed lens endorsement or objection on an open card."""
    cid = str(card_id or "").upper()
    lens_id = str(lens or "").strip().lower()
    v = str(verdict or "approve").strip().lower()
    _validate_endorse(project, cid, person, lens_id, v)
    entry = {"person": person.strip(), "persona": persona, "lens": lens_id, "verdict": v,
             "note": str(note or "").strip()[:400], "at": project.factory.clock.stamp()}
    store = _read_all(project)
    who = person.strip().casefold()
    rows = [r for r in store.get(cid, []) if str(r.get("person", "")).casefold() != who or r.get("lens") != lens_id]
    rows.append(entry)
    store[cid] = rows
    project.write(FILE, store)
    project.log("card_endorsed", {"card": cid, "person": person.strip(), "persona": persona,
                                  "lens": lens_id, "verdict": v})
    return status(project, cid)


def _quorum_summary(distinct_n: int, req: int, obj_n: int, missing: list[str], req_lenses: bool) -> str:
    parts = [f"{distinct_n}/{req} distinct approvals"]
    if obj_n:
        parts.append(f"{obj_n} objection(s)")
    if missing and req_lenses:
        parts.append(f"missing lenses: {', '.join(missing)}")
    return ", ".join(parts)


def _split_rows(rows: list[dict[str, Any]]) -> tuple[list[str], list[str], int]:
    approvals = [r for r in rows if r.get("verdict") == "approve"]
    objections = sum(1 for r in rows if r.get("verdict") == "object")
    distinct = sorted({str(r["person"]) for r in approvals if r.get("person")})
    covered = sorted({str(r["lens"]) for r in approvals if r.get("lens")})
    return distinct, covered, objections


def status(project: Any, card_id: str) -> dict[str, Any]:
    """Compute N-of-M approval quorum & lens coverage status for one card."""
    cid = str(card_id or "").upper()
    card = Canon(project).get_card(cid)
    pol = policy(project)
    rows = _read_all(project).get(cid, [])
    distinct, covered, objections = _split_rows(rows)
    text = f"{card.get('title') or ''}\n{card.get('body') or ''}"
    missing = [x["id"] for x in judgement.analyze_item(text, covered_lenses=covered)["missing"]]
    satisfied = len(distinct) >= pol["required_approvals"] and not objections
    if pol["require_touched_lenses"] and missing:
        satisfied = False
    summary = _quorum_summary(len(distinct), pol["required_approvals"], objections,
                              missing, pol["require_touched_lenses"])
    return {"card": cid, "policy": pol, "endorsements": rows, "distinct_approvers": distinct,
            "approvals_count": len(distinct), "objections_count": objections,
            "lenses_covered": covered, "missing_lenses": missing, "satisfied": satisfied, "summary": summary}


__all__ = ["endorse", "policy", "set_policy", "status"]
