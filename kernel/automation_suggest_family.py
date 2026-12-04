"""Suggestions by a project's family and by what Health measured (FR-AUM1, beside kernel/automation_suggest_more.py).

kernel/automation_suggest.py offers by a project's shape (a game builds nightly, an ML pipeline evaluates weekly, a
knowledge base re-scans). These rules add two more, each with the evidence it read:

- ``harness_nightly``: a harness or agentic-workflow project (``HARNESS`` profiles) with a repository: run its
  harness and eval tests every night at 03:30, told on a failure when a channel exists. With no test command
  Rihmasto knows it is offered as unavailable, with the fix: map its test runner on Health;
- ``ci_failed_notify``: Health's CI check is on and has measured (a passed or failed result exists, the fact
  ``ci_measured``): tell a person when the automatic checks on GitHub fail (a ``check_ran_failed`` record of the
  ``ci`` check), by the project's channel, else as a signal on the delivery square. Before the CI check measured,
  there is nothing to be told of, and it is not offered.

What Health owns stays Health's: fixing the CI link and triaging secret-scan hits are Health's fixes, never
suggestions here. Reading only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Facts = dict[str, Any]
HARNESS = ("harness_engineering", "agentic_workflow", "harness", "ops_agent")
NO_TESTS = ("it states no test command Rihmasto knows: map its test runner on Health (the project's own runner), "
            "then its harness runs every night")


def _harness_nightly(f: Facts, sub: str | None) -> dict[str, Any] | None:
    from kernel.automation_suggest import _s, _scope, _told

    if str(f.get("profile") or "").lower() not in HARNESS or not f.get("repository"):
        return None
    draft = _told({"name": "Nightly harness and eval tests", "trigger": {"kind": "schedule", "daily": "03:30"},
                   "action": {"kind": "command"}, "scope": _scope(f)}, sub)
    told = "; told when it fails" if sub else ""
    s = _s("harness_nightly", f"Run its harness and eval tests every night{told}",
           "it is a harness or an agentic workflow: its evals drift with the models and tools it calls even when "
           "its code does not, so they run every night", draft)
    if not f.get("tests"):
        s["blocked"] = NO_TESTS
    return s


def only_check(a: dict[str, Any]) -> str | None:
    """The one check an automation reacts to, when its guard is a field guard on the check (``check`` equals
    ``ci``): such an automation tells of that check's failures only, never another's."""
    g = a.get("guard") or {}
    return str(g.get("equals")) if g.get("kind") == "field" and g.get("key") == "check" else None


def ci_key(checks: Any) -> str | None:
    """The CI check's key among the enabled checks (``ci`` or a named one, ``ci:main``), or None."""
    return next((str(k) for k in checks or [] if str(k).split(":")[0] == "ci"), None)


def ci_ran(checks: list[str]) -> bool:
    """Whether Health's CI check is among the enabled checks (``ci`` or a named one, ``ci:main``)."""
    return ci_key(checks) is not None


def _ci_failed_notify(f: Facts, sub: str | None) -> dict[str, Any] | None:
    from kernel.automation_suggest import _s, _scope, _tell

    if not (ci_ran(f.get("checks") or []) and f.get("ci_measured")):
        return None
    draft = {"name": "Automatic checks on GitHub failed", "trigger": {"kind": "event", "types": ["check_ran_failed"]},
             "guard": {"kind": "field", "key": "check", "equals": ci_key(f.get("checks"))},
             "action": _tell(f, sub, "{project}: its automatic checks on GitHub failed"), "scope": _scope(f)}
    last = f.get("ci_verdict") or "measured"
    return _s("ci_failed_notify", "Tell me when its automatic checks on GitHub fail",
              f"Health reads its CI runs (the last one {last}): a failure there should reach a person the same hour",
              draft)


def facts(project: Any) -> Facts:
    """What these rules read beyond kernel/automation_suggest.py's facts: whether the CI check measured, and its
    last verdict."""
    from kernel.checks import store as cstore

    rows = [r for k in cstore.enabled(project) if k.split(":")[0] == "ci" for r in cstore.results(project, k, 1)]
    last = max(rows, key=lambda r: str(r.get("at")), default=None)
    verdict = (last or {}).get("verdict")
    return {"ci_measured": verdict in ("passed", "failed"), "ci_verdict": verdict}


RULES: tuple[Callable[[Facts, str | None], dict[str, Any] | None], ...] = (_harness_nightly, _ci_failed_notify)

__all__ = ["HARNESS", "NO_TESTS", "RULES", "ci_key", "ci_ran", "facts", "only_check"]
