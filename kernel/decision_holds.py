"""A decision held until its quorum is met (FR-QRM1): the project's N-of-M rule acts, not only reports.

kernel/quorum.py keeps a project's policy (how many distinct approvals, no self-approval, every touched viewpoint
covered) and the signed endorsements on a card. ``check`` is called by kernel/canon.py when a person decides a card:

- approving a card whose kind the policy covers (``kinds``; by default change, enforcement, road and deploy-gate
  cards) needs the distinct approving endorsements plus this decider to reach ``required_approvals``; with
  ``no_self_approval`` the card's submitter may not decide it; with ``require_touched_lenses`` every viewpoint the
  card touches has an approving endorsement. Otherwise ``DecisionRefused`` names what is missing and who may endorse;
- reject, defer, refuse and every other verdict are never held;
- working alone (one person in the home, kernel/teams.py ``is_solo``) the quorum steps aside: solo has no approvals;
- an approved enforcement card that overrides a block says why (moved here from canon, FR-ENF2).

``status`` is the same read for the cockpit's 'Held: needs 1 more approval (security viewpoint)' and Ask Rihma.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused

KINDS = ("change", "enforcement", "road", "deploy_gate")
APPROVING = {("change", "accept"), ("enforcement", "approve"), ("road", "configured"), ("deploy_gate", "approve"),
             ("approval", "approve"), ("validation", "accept")}


def kinds(project: Any) -> tuple[str, ...]:
    raw = project.meta.get("quorum") if isinstance(project.meta.get("quorum"), dict) else {}
    got = raw.get("kinds")
    return tuple(str(k) for k in got) if isinstance(got, list) and got else KINDS


def solo(project: Any) -> bool:
    from kernel import teams

    try:
        return teams.is_solo(project.factory)
    except (OSError, ValueError, KeyError):
        return True


def _submitter(card: dict[str, Any]) -> str:
    from kernel import quorum

    return quorum._proposer_of(card)


def _strict(pol: dict[str, Any]) -> bool:
    return bool(pol["required_approvals"] > 1 or pol["no_self_approval"] or pol["require_touched_lenses"])


def _said(missing: int, lenses: list[str], me: bool, objections: int) -> str:
    """'Held: needs 1 more approval and the security viewpoint. Endorse it ...', or '' when nothing holds it."""
    parts = ([f"{missing} more approval{'s' if missing != 1 else ''}"] if missing else []) + \
        ([f"the {', '.join(lenses)} viewpoint{'s' if len(lenses) != 1 else ''}"] if lenses else [])
    if me:
        why = "you opened it, so another person decides it"
    elif parts:
        why = f"needs {' and '.join(parts)}"
    elif objections:
        why = f"{objections} objection(s) stand"
    else:
        return ""
    return f"Held: {why}. Endorse it from a viewpoint (Endorse), or ask a colleague to."


def status(project: Any, card: dict[str, Any], person: str | None = None) -> dict[str, Any]:
    """Whether approving the card by ``person`` would be held, and why: ``held``, ``missing`` (approvals, lenses),
    ``said`` ('Held: needs 1 more approval (security viewpoint)')."""
    from kernel import quorum

    pol = quorum.policy(project)
    out: dict[str, Any] = {"card": card.get("id"), "policy": pol, "held": False, "missing": 0, "lenses": [],
                           "self": False, "solo": solo(project), "said": "",
                           "covered": card.get("kind") in kinds(project)}
    if not out["covered"] or not _strict(pol) or card.get("state", "open") != "open":
        return out
    if out["solo"]:
        return out | {"said": "Working alone, the quorum steps aside: solo has no approvals."}
    st = quorum.status(project, str(card["id"]))
    me_name = (person or "").strip().casefold()
    who = {p.casefold() for p in st["distinct_approvers"]} | ({me_name} if me_name else set())
    missing = max(0, pol["required_approvals"] - len(who))
    lenses = st["missing_lenses"] if pol["require_touched_lenses"] else []
    me = bool(me_name and pol["no_self_approval"] and _submitter(card).casefold() == me_name)
    said = _said(missing, lenses, me, st["objections_count"])
    return out | {"held": bool(said), "missing": missing, "lenses": lenses, "self": me, "said": said,
                  "approvers": st["distinct_approvers"]}


def satisfied(project: Any, card: dict[str, Any]) -> bool:
    """Whether a decided card met its quorum, the decider's own approval counted (the DEO's ``quorum_satisfied``): a
    verdict that is no approval, a kind the policy does not cover and a decision taken working alone always did."""
    from kernel import quorum

    d = card.get("decision") or {}
    if (card.get("kind"), d.get("verdict")) not in APPROVING or card.get("kind") not in kinds(project) or solo(project):
        return True
    pol, st = quorum.policy(project), quorum.status(project, str(card["id"]))
    who = {p.casefold() for p in st["distinct_approvers"]} | {str(d.get("person") or "").strip().casefold()} - {""}
    lenses = st["missing_lenses"] if pol["require_touched_lenses"] else []
    return len(who) >= pol["required_approvals"] and not st["objections_count"] and not lenses


def check(canon: Any, card: dict[str, Any], verdict: str, person: str, persona: str, reason: str) -> None:
    """Refuse a decision the project's rules hold; nothing else is refused here."""
    if (card["kind"], verdict) == ("enforcement", "approve") and card.get("blocking") and not str(reason).strip():
        raise DecisionRefused(f"approving {card['id']} is an override: say why, it is recorded with it (FR-ENF2)")
    if (card["kind"], verdict) not in APPROVING:
        return
    st = status(canon.project, card, person)
    if st["held"]:
        raise DecisionRefused(f"{card['id']} is held by the project's quorum: {st['said']}")


__all__ = ["APPROVING", "KINDS", "check", "kinds", "satisfied", "solo", "status"]
