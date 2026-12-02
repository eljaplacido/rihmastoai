"""A run a confidential project refused, read from its own records (FR-NXT1).

The refusal lived only in the cockpit's memory of its last job: the project's API said "refused", while the header,
Start here and Ask (which read the records) said "Ready: Advance the project", an Advance that would be refused
again. The records hold it: the run's step logs ``confidential_refused`` (kernel/confidential.py) with the hosted
roles. It stands while

- the newest step of a run on the project is that refusal (no step ran after it: a spec written, a cell run, a merge),
- the project is still confidential, and
- the routing still sends one of those roles to a hosted endpoint (a person routed them to a local model in Models
  setup: Run again goes).

Reading only.
"""

from __future__ import annotations

from typing import Any

# What a run's step records when it went on: after one of these, an older refusal no longer holds the run.
WENT_ON = ("intake_done", "intake_rerun", "spec_written", "contract_compiled", "cell_ran", "merged", "delivered",
           "release_done")


def _last_refusal(project: Any) -> dict[str, Any] | None:
    from kernel.change_outcome import RUN_WHERE

    # only the run's own refusals count: the console or Ask refused later leaves the run's refusal standing
    recs = [r for r in project.ledger().of_kind("confidential_refused", *WENT_ON)
            if r["event"]["kind"] != "confidential_refused"
            or (r["event"].get("payload") or {}).get("where") in RUN_WHERE]
    newest = recs[-1] if recs else None
    return newest if newest is not None and newest["event"]["kind"] == "confidential_refused" else None


def standing(project: Any) -> dict[str, Any] | None:
    """The refusal that holds the project's run now, with the roles to route and what to do; None when none does."""
    from kernel import confidential

    if not confidential.confidential(project):
        return None
    try:
        rec = _last_refusal(project)
    except (OSError, ValueError):
        return None
    if rec is None:
        return None
    payload = rec["event"].get("payload") or {}
    roles = sorted({str(h.get("role")) for h in payload.get("hosted") or [] if h.get("role")})
    why = confidential.refusal(roles or list(confidential.ROLES))
    if not why:
        return None
    named = " and ".join(roles) if roles else "its roles"
    hosted = f"the {named} role{'s go' if len(roles) != 1 else ' goes'} to a hosted model"
    return {"roles": roles, "at": rec["event"].get("at"), "where": payload.get("where"), "why": why, "hosted": hosted,
            "label": f"Route the {named} role{'s' if len(roles) != 1 else ''} to a local model, then run it again",
            "said": f"its last run was refused: the project is confidential and the {named} "
                    f"role{'s go' if len(roles) != 1 else ' goes'} to a hosted model, so nothing was sent; Advance "
                    "is refused the same way until Models setup routes "
                    f"{'them' if len(roles) != 1 else 'it'} to a model on this machine or your private network"}


__all__ = ["WENT_ON", "standing"]
