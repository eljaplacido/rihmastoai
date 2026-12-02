"""Who may confirm an Ask Rihma operation (FR-ASK1): a proposal the route would refuse for the asking persona is
never offered as if it would run. The answer says whose act it is instead, so the person can switch persona or ask.

The personas come from the same rules the routes apply: a check is set and run by kernel/checks ``ENABLERS``; what IT
checks, eval sets and assessments by kernel/itops_chat.py ``allowed``. An operation with no rule here is checked by
its route alone, as before.
"""

from __future__ import annotations

from typing import Any

CHECK_OPS = ("run_check", "enable_check", "disable_check")


def who_may(op: str, args: dict[str, Any]) -> tuple[str, ...] | None:
    """The personas whose write the operation is, or None when only its route decides."""
    from kernel import itops_chat
    from kernel.checks import ENABLERS

    if op in CHECK_OPS:
        return tuple(ENABLERS)
    if op in itops_chat.OPS:
        return tuple(itops_chat.allowed(op, args))
    return None


def refused(op: str, args: dict[str, Any], persona: str | None) -> str | None:
    """Why the persona may not confirm the operation, with whose act it is; None when it may."""
    who = who_may(op, args)
    if who is None or not persona or persona in who:
        return None
    names = " or ".join(w.replace("_", " ") for w in who)
    return (f"that is for the {names} persona, not {persona.replace('_', ' ')}: switch persona in the person chip, "
            "or ask one of them")
