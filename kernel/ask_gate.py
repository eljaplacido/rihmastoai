"""Who may confirm an Ask Rihma operation (FR-ASK1): a proposal the route would refuse for the asking persona is
never offered as if it would run. The answer says whose act it is instead, so the person can switch persona or ask.

The personas come from the same rules the routes apply: a check is set and run by kernel/checks ``ENABLERS``; what IT
checks, eval sets and assessments by kernel/itops_chat.py ``allowed``; an epic accepted, reopened or its own epic
linked by kernel/epics.py ``DECIDERS``. An operation with no rule here is checked by
its route alone, as before.
"""

from __future__ import annotations

from typing import Any

CHECK_OPS = ("run_check", "enable_check", "disable_check",
             # Health's acts (FR-HLT2): the personas that set checks and judge secret-scan hits (the same set)
             "exclude_secret_path", "revoke_secret_exclusion", "set_ci_repo", "exclude_check_folder", "run_checks")
EPIC_OPS = ("accept_epic", "reopen_epic", "link_own_epic")   # a product owner's or business owner's (FR-S2-AC-4..6)


def who_may(op: str, args: dict[str, Any]) -> tuple[str, ...] | None:
    """The personas whose write the operation is, or None when only its route decides."""
    from kernel import itops_chat
    from kernel.checks import ENABLERS
    from kernel.epics import DECIDERS

    if op in CHECK_OPS or op == "check_deployment":
        return tuple(ENABLERS)
    if op in EPIC_OPS:
        return tuple(DECIDERS)
    if op in ("follow_deployment", "unfollow_deployment"):   # following existing deployments (FR-DPL3)
        return tuple(__import__("kernel.deploy_follow", fromlist=["FOLLOWERS"]).FOLLOWERS)
    if op in ("propose_cleanup", "apply_cleanup", "set_store_budget"):   # the home's disk: IT's or operations' (DAT1)
        return tuple(__import__("kernel.data_stores", fromlist=["CLEANERS"]).CLEANERS)
    if op in itops_chat.OPS:
        return tuple(itops_chat.allowed(op, args))
    if op in __import__("kernel.notify_chat", fromlist=["OPS"]).OPS:   # a notification channel is IT's (FR-NOT1)
        return ("it",)
    return None


def refused(op: str, args: dict[str, Any], persona: str | None) -> str | None:
    """Why the persona may not confirm the operation, with whose act it is; None when it may."""
    who = who_may(op, args)
    if who is None or not persona or persona in who:
        return None
    names = " or ".join(w.replace("_", " ") for w in who)
    return (f"that is for the {names} persona, not {persona.replace('_', ' ')}: switch persona in the person chip, "
            "or ask one of them")
