"""Standing approvals for agent actions, and the approval load (FR-APL1): governance that steps aside when it is not
needed, without anyone losing track of who allowed what.

An agent that asks before acting (kernel/action_gate.py) waits for a person. When most of what it asks is routine,
waiting on every ask is approval fatigue: people approve without looking, which is worse than a rule. So a person
may set a **standing rule** on a project: actions up to a risk level (optionally only from named agents, and only on
targets matching given patterns) are approved at once, in that person's name, with the rule's id beside it, up to a
number per day and until a date. A **critical** action is never approved by a rule. Every change of the rules and
every action they approve is in the ledger, and the rule's author is the one accountable for it.

Presets name the common choices: ``strict`` (every action waits for a person), ``balanced`` (low risk is approved
by rule), ``light`` (everything below critical is approved by rule; for a personal or throw-away project). A project
with no rules is strict, as before. Whatever the level, an action that reaches outside the machine (a deploy, release,
publish, push or apply: kernel/action_gate.py ``outward``) waits for a person unless the rule names its agents or
targets, so a preset alone never ships anything.

The **load** says how the approvals are going: what waits and for how long, what rules approved, how fast people
decide, and, when the queue grows or approvals look rubber-stamped, what would ease it: a preset, a batch decision,
or delegating a card kind (kernel/delegation.py). It only warns; it never slows anything down by itself.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "approval_rules.json"
RISKS = ("low", "medium", "high", "critical")
NEVER_BY_RULE = "critical"
PRESETS: dict[str, str | None] = {"strict": None, "balanced": "low", "light": "high"}
DEFAULT_DAILY_CAP = 50
MAX_DAILY_CAP = 1000
DEFAULT_DAYS = 30
MAX_DAYS = 90
WAIT_WARN_HOURS = 4.0          # the inbox target the design names; past it the load warns
QUEUE_WARN = 5                 # pending asks at which the load suggests easing them


def _parse(stamp: object) -> dt.datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        when = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.UTC)


def _now(project: Any) -> dt.datetime:
    return _parse(project.factory.clock.stamp()) or dt.datetime.now(dt.UTC)


def rules(project: Any) -> dict[str, Any]:
    """The project's standing rule for agent actions, with whether it is in force now. No rule is ``strict``."""
    rule = project.read(FILE, None)
    if not isinstance(rule, dict) or not rule.get("max_risk"):
        return {"preset": "strict", "max_risk": None, "active": False, "rule": None,
                "presets": {k: v for k, v in PRESETS.items()}}
    until = _parse(rule.get("until"))
    active = until is not None and _now(project) < until     # a rule without an end is not in force
    return {"preset": rule.get("preset") or "custom", "max_risk": rule["max_risk"], "active": active,
            "rule": rule, "approved_today": approved_today(project, rule.get("id")),
            "presets": {k: v for k, v in PRESETS.items()}}


def _level(preset: str | None, max_risk: str | None) -> str | None:
    """The highest risk a rule approves, from a preset or a level; None is strict. Never critical."""
    if preset is not None and preset not in PRESETS:
        raise ValueError(f"preset must be one of {', '.join(PRESETS)}")
    level = PRESETS[preset] if preset is not None else (str(max_risk).strip().lower() if max_risk else None)
    if level == NEVER_BY_RULE:
        raise ValueError("a critical action is never approved by a rule: it always waits for a person")
    if level is not None and level not in RISKS:
        raise ValueError(f"max_risk must be one of {', '.join(RISKS[:-1])}")
    return level


def _whole(value: object, name: str, low: int, high: int, default: int) -> int:
    """A whole number between ``low`` and ``high``, or the refusal that says so (never a crash on "x" or 1e999)."""
    if value is None or value == "":
        return default
    try:
        number = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} is a whole number between {low} and {high}") from None
    if not low <= number <= high:
        raise ValueError(f"{name} is between {low} and {high}")
    return number


def _bounds(daily_cap: object, days: object) -> tuple[int, int]:
    """A rule's approvals per day and its length in days: every rule ends, at most MAX_DAYS after it is set."""
    return (_whole(daily_cap, "daily_cap", 1, MAX_DAILY_CAP, DEFAULT_DAILY_CAP),
            _whole(days, "days", 1, MAX_DAYS, DEFAULT_DAYS))


def _signer_of(project: Any, person: str, persona: str) -> dict[str, Any]:
    """With access enforced: the verified identity setting the rule must be granted this persona here, and is kept,
    so the rule stops the moment IT takes that grant away (as a delegation does, kernel/delegation.py)."""
    from kernel.access import require
    from kernel.people import SIGNER

    require(project, person, persona)
    signer = SIGNER.get()
    if signer is not None and signer.name == person:
        return {"identity": signer.id, "groups": list(signer.groups)}
    return {}


def set_rules(project: Any, *, person: str, persona: str, preset: str | None = None, max_risk: str | None = None,
              agents: list[str] | None = None, targets: list[str] | None = None,
              daily_cap: object = None, days: object = None, reason: str = "") -> dict[str, Any]:
    """A person sets (or, with ``strict``, ends) the project's standing rule. Signed and in the ledger."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a standing approval is a person's act")
    level = _level(preset, max_risk)
    before = project.read(FILE, None)
    before = before if isinstance(before, dict) else None
    n = int(before.get("n", 0)) if before else 0          # ids keep counting across strict: AR-1, AR-2, ...
    if level is None:
        project.write(FILE, {"n": n, "max_risk": None})
        project.log("approval_rules_set", {"preset": "strict", "max_risk": None, "person": person,
                                           "persona": persona, "reason": reason[:400],
                                           "ended": before.get("id") if before and before.get("max_risk") else None})
        return rules(project)
    cap, span = _bounds(daily_cap, days)
    who = _signer_of(project, person.strip(), persona)
    now = _now(project)
    rule = {"id": f"AR-{n + 1}", "n": n + 1, "preset": preset or "custom", "max_risk": level,
            "agents": sorted({str(a).strip() for a in (agents or []) if str(a).strip()}),
            "targets": [str(t).strip() for t in (targets or []) if str(t).strip()],
            "daily_cap": cap, "by": person.strip(), "persona": persona, **who,
            "since": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "until": (now + dt.timedelta(days=span)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "reason": reason.strip()[:400]}
    project.write(FILE, rule)
    project.log("approval_rules_set", {k: rule[k] for k in ("id", "preset", "max_risk", "agents", "targets",
                                                             "daily_cap", "until")}
                | {"person": person.strip(), "persona": persona, "reason": rule["reason"]})
    return rules(project)


def approved_today(project: Any, rule_id: str | None) -> int:
    """How many actions this rule approved today, from the ledger: the queue keeps only its last 100 asks, the ledger
    keeps every ``action_auto_approved`` record, so the daily cap cannot be outrun by asking more."""
    today = _now(project).date()
    count = 0
    for rec in project.ledger().of_kind("action_auto_approved"):
        event = rec["event"]
        when = _parse(event.get("at"))
        if event["payload"].get("rule") == rule_id and when is not None and when.date() == today:
            count += 1
    return count


_GLOB_PART = re.compile(r"\*\*|\*|\?|[^*?]+")


def _glob(target: str, pattern: str) -> bool:
    """A path pattern as people mean it: ``*`` and ``?`` stay inside one folder, ``**`` crosses folders, and a
    target that climbs out (``..``) or starts at the root never matches."""
    path = target.replace("\\", "/")
    if not path or path.startswith("/") or ".." in path.split("/") or re.match(r"^[A-Za-z]:", path):
        return False
    rx = "".join({"**": ".*", "*": "[^/]*", "?": "[^/]"}.get(p, re.escape(p)) for p in _GLOB_PART.findall(pattern))
    return re.fullmatch(rx, path) is not None


def _author_still_may(project: Any, rule: dict[str, Any]) -> bool:
    """With access enforced, the rule's author is checked again as their identity: a grant IT removed stops it."""
    from kernel.access import require, signing
    from kernel.people import Identity

    ident = Identity(rule["identity"], rule["by"], tuple(rule.get("groups") or ())) if rule.get("identity") else None
    try:
        with signing(ident):
            require(project, rule["by"], rule["persona"])
    except DecisionRefused:
        return False
    return True


def _held_by(rule: dict[str, Any], item: dict[str, Any]) -> str | None:
    """Why the rule does not cover this action (its risk, agent or target), or None."""
    risk = item.get("risk")
    if risk == NEVER_BY_RULE:
        return "a critical action always waits for a person"
    if risk not in RISKS or RISKS.index(risk) > RISKS.index(rule["max_risk"]):
        return f"{risk} risk is above standing rule {rule['id']}'s {rule['max_risk']}"
    if item.get("outward") and not (rule["agents"] or rule["targets"]):
        return (f"a deploy or publish always waits for a person under standing rule {rule['id']}: only a rule that "
                "names its agents or targets approves one")
    if rule["agents"] and item.get("agent") not in rule["agents"]:
        return f"agent {item.get('agent')} is not named in standing rule {rule['id']}"
    if rule["targets"] and not any(_glob(str(item.get("target") or ""), t) for t in rule["targets"]):
        return f"target {item.get('target') or '(none)'} matches none of standing rule {rule['id']}'s"
    return None


def matching(project: Any, item: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """The standing rule that approves this action now, or None and why not (said on the ask, so the agent and the
    person both see why it waits)."""
    state = rules(project)
    rule = state["rule"]
    if rule is None:
        return None, "no standing rule: every action waits for a person"
    if not state["active"]:
        return None, f"standing rule {rule['id']} ended {rule.get('until')}"
    why = _held_by(rule, item)
    if why:
        return None, why
    if state["approved_today"] >= rule["daily_cap"]:
        return None, f"standing rule {rule['id']} reached its {rule['daily_cap']} approvals for today"
    if not _author_still_may(project, rule):
        return None, f"standing rule {rule['id']}'s author {rule['by']} may no longer act as {rule['persona']} here"
    return rule, f"approved by standing rule {rule['id']} ({rule['by']}, up to {rule['max_risk']} risk)"


def _hours(a: dt.datetime | None, b: dt.datetime | None) -> float | None:
    return None if a is None or b is None else round((b - a).total_seconds() / 3600, 2)


def load(project: Any) -> dict[str, Any]:
    """How the approvals on this project are going, and what would ease them. It warns; it never throttles."""
    from kernel import action_gate
    now = _now(project)
    asks = action_gate.list_requests(project)
    pending = [r for r in asks if r.get("state") == "pending"]
    waits = [h for h in (_hours(_parse(r.get("created")), now) for r in pending) if h is not None]
    decided = [r for r in asks if r.get("decision")]
    by_rule = [r for r in decided if r["decision"].get("rule")]
    by_person = [r for r in decided if not r["decision"].get("rule")]
    quick = _quick(by_person)
    cards = _open_cards(project)
    state = rules(project)
    oldest = max(waits) if waits else 0.0
    advice = (_queue_advice(len(pending), oldest, state["rule"] is None)
              + _stamp_advice(len(quick), len(by_person)) + _card_advice(len(cards)))
    return {"project": project.pid, "pending": len(pending), "oldest_hours": round(oldest, 2),
            "target_hours": WAIT_WARN_HOURS, "open_cards": len(cards), "decided": len(by_person),
            "approved_by_rule": len(by_rule), "quick_decisions": len(quick), "rules": state,
            "warning": bool(advice), "advice": advice}


def _quick(by_person: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Decisions a person made within a minute of the ask, with no note: what rubber-stamping looks like."""
    out = []
    for r in by_person:
        d = r["decision"]
        h = _hours(_parse(r.get("created")), _parse(d.get("at")))
        if h is not None and h * 3600 < 60 and not d.get("note"):
            out.append(r)
    return out


def _open_cards(project: Any) -> list[Any]:
    from kernel.canon import Canon
    try:
        return Canon(project).cards()
    except (OSError, KeyError, ValueError):
        return []


def _queue_advice(pending: int, oldest: float, no_rule: bool) -> list[dict[str, Any]]:
    if pending < QUEUE_WARN and oldest <= WAIT_WARN_HOURS:
        return []
    out = [{"kind": "batch", "say": f"{pending} agent actions wait (the oldest {oldest:.1f} h): decide the low-risk "
            "ones together with Approve selected."}]
    if no_rule:
        out.append({"kind": "preset", "preset": "balanced",
                    "say": "Most asks are routine? A balanced standing rule approves low-risk actions at once, in "
                           "your name, and still holds every medium, high and critical one."})
    return out


def _stamp_advice(quick: int, by_person: int) -> list[dict[str, Any]]:
    if by_person < 4 or quick * 2 <= by_person:
        return []
    return [{"kind": "rubber-stamp", "say": f"{quick} of {by_person} decisions were made in under a minute with no "
             "note: either look closer or let a standing rule take the routine ones, so the ones a person decides "
             "get a real look."}]


def _card_advice(cards: int) -> list[dict[str, Any]]:
    if cards < QUEUE_WARN:
        return []
    return [{"kind": "delegate", "say": f"{cards} cards are open: decide several at once, or delegate a kind of card "
             "the factory's rules can settle (Delegate, up to a week)."}]


__all__ = ["PRESETS", "load", "matching", "rules", "set_rules"]
