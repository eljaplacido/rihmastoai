"""What became of an accepted change: carried out, or accepted and not applied, with what to do next (sweep
SW-board-6).

A person accepts a change card and the run carries it into the spec and the contract (kernel/change.py
``apply_change``). When the compiler refuses it, or the amendment changes nothing, the run said so only in its own
history, which only the raw job log kept: the Board went on showing the hand-off "In progress: the builder cell
builds it" and the posture rows "Filed as C-0002" a day later. Now:

- the run records ``change_not_applied`` in the project's ledger, once per card and reason;
- ``outcome`` says what became of a card: ``applied``, ``not_applied`` (with why) or None (nothing yet);
- a not-applied change says the next steps: hand it to a coding agent where the code is, change it there, or close
  the change.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import Canon

NEXT = ("hand it to a coding agent where the project's code is (Hand off on the Board), change it there yourself, "
        "or close the change if it is no longer wanted")


def apply_accepted(project: Any, model: Any, history: list[Any], *, upstream_only: bool = False) -> None:
    """Every change card a person accepted and nothing has carried out yet (an assessment's finding, a change filed
    in the cockpit or by an agent) goes into the spec and the contract now: accepting it is the decision, so the
    person never needs a further step to put it under way. One the compiler refuses, or that changes nothing,
    stays open with why, in the run's history and once in the ledger. An accepted upstream change is taken in
    (kernel/upstream_cards.py); a sync carries out only those (``upstream_only``)."""
    from kernel import upstream_cards
    from kernel.change import apply_change

    ledger = project.ledger()
    done = {r["event"]["payload"].get("card") for r in ledger.of_kind("change_applied", "upstream_taken_in")}
    done |= {r["event"]["payload"].get("card") for r in ledger.of_kind("handoff_opened")}   # a release's own
    said = {(r["event"]["payload"].get("card"), r["event"]["payload"].get("why"))
            for r in ledger.of_kind("change_not_applied")}
    for card in Canon(project).cards(state=None, kind="change"):
        if (card.get("decision") or {}).get("verdict") != "accept" or card["id"] in done:
            continue
        upstream = upstream_cards.is_upstream(card)    # an upstream change is taken in, not a spec amendment
        if upstream_only and not upstream:
            continue
        try:
            applied = (upstream_cards.take_in(project, card["id"]) if upstream
                       else apply_change(project, card["id"], model=model))
        except ValueError as exc:      # it changed nothing, or the compiler refused it: said, not dropped
            history.append({"change_not_applied": {"card": card["id"], "why": str(exc)}})
            if (card["id"], str(exc)) not in said:
                project.log("change_not_applied", {"card": card["id"], "why": str(exc)[:300]})
            continue
        history.append({"upstream_taken_in": applied} if upstream else
                       {"change_applied": {"card": card["id"], "class": applied["class"],
                                           "changed": applied["changed"]}})


def outcome(project: Any, card_id: str | None) -> dict[str, Any] | None:
    """What became of an accepted change card: applied, not applied (why, and what next), or None."""
    if not card_id:
        return None
    last = None
    for kind in ("change_applied", "upstream_taken_in", "change_not_applied"):
        for r in project.ledger().of_kind(kind):
            pl = r["event"].get("payload") or {}
            if pl.get("card") == card_id and (last is None or r.get("seq", 0) > last[0]):
                last = (r.get("seq", 0), kind, pl, r["event"].get("at"))
    if last is None:
        return _from_last_run(project, card_id)
    if last[1] != "change_not_applied":
        return {"state": "applied", "at": last[3], "seq": last[0], "taken_in": last[1] == "upstream_taken_in"}
    return {"state": "not_applied", "why": str(last[2].get("why") or ""), "at": last[3], "next": NEXT, "seq": last[0]}


def _from_last_run(project: Any, card_id: str) -> dict[str, Any] | None:
    """A run from before the ledger recorded it: the newest finished run's own history (kernel/run_history.py)."""
    from kernel import run_history

    got = run_history.card_outcome(project, card_id)
    if not got or got["kind"] != "change_not_applied":
        return None                  # an applied change is in the ledger already (change_applied)
    return {"state": "not_applied", "why": got["why"], "at": got["at"], "next": NEXT, "seq": 0}


# What the run after it did, once the change was carried into the spec. Only a refusal of the run's own steps
# stops it (the console or Ask refused on a confidential project is not the run); a builder cell that ran on it, or
# a merge, says it was built.
RUN_WHERE = ("build", "holdouts", "spec", "intake")
REFUSED = ("the run after it was refused: the project is confidential and a role it needs goes to a hosted model. "
           "Next: route that role to a model on this machine or your private network in Models setup, then run it "
           "again")


def _after(project: Any, seq: int) -> str | None:
    """The newest thing the run did after the change went into the spec: refused, built, merged or None."""
    seen: list[tuple[int, str]] = []
    for r in project.ledger().of_kind("confidential_refused", "cell_ran", "merged"):
        kind, where = r["event"]["kind"], (r["event"].get("payload") or {}).get("where")
        if r.get("seq", 0) > seq and (kind != "confidential_refused" or where in RUN_WHERE):
            seen.append((r.get("seq", 0), {"confidential_refused": "refused", "cell_ran": "built"}.get(kind, kind)))
    return max(seen)[1] if seen else None


def _running(project: Any) -> bool:
    from kernel import status as kstatus

    try:
        return bool(kstatus.live(project).get("running"))
    except (OSError, ValueError):
        return False


def run_lane(project: Any, card_id: str, who: str) -> tuple[str, str]:
    """Where an accepted change handed to the builder cell stands on the Board: not applied (blocked, with next
    steps), carried into the spec and built now, stopped by the run after it, or waiting for the next run."""
    got = outcome(project, card_id)
    if got is None:
        return "planned", f"{card_id} was accepted: {who} builds it on the next run (Advance)"
    if got["state"] == "not_applied":
        return "blocked", f"{card_id} was accepted but not applied: {got['why']}. Next: {got['next']}"
    if _running(project):
        return "in_progress", f"{card_id} is in the spec: {who} builds it now"
    after = _after(project, got["seq"])
    if after == "refused":
        return "blocked", f"{card_id} is in the spec, and {REFUSED}"
    if after == "merged":
        return "done", f"{card_id} is in the spec, and {who} built it and it was merged"
    if after == "built":
        return "review", f"{card_id} is in the spec, and {who} built it: its requirement's cards show the gate"
    return "planned", f"{card_id} is in the spec: {who} builds it on the next run (Advance)"


def said(project: Any, card_id: str | None) -> str | None:
    """A card's outcome in words, for a row that says it was filed."""
    got = outcome(project, card_id)
    if got is None:
        return None
    if got["state"] == "applied":
        return "accepted and taken in" if got.get("taken_in") else "accepted and carried into the spec"
    return f"accepted, not applied: {got['why']}. Next: {got['next']}"


__all__ = ["NEXT", "apply_accepted", "outcome", "run_lane", "said"]
