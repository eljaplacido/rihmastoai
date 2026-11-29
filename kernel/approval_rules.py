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
with no rules is strict, as before.

The **load** says how the approvals are going: what waits and for how long, what rules approved, how fast people
decide, and, when the queue grows or approvals look rubber-stamped, what would ease it: a preset, a batch decision,
or delegating a card kind (kernel/delegation.py). It only warns; it never slows anything down by itself.
"""

from __future__ import annotations

import datetime as dt
import fnmatch
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "approval_rules.json"
RISKS = ("low", "medium", "high", "critical")
NEVER_BY_RULE = "critical"
PRESETS: dict[str, str | None] = {"strict": None, "balanced": "low", "light": "high"}
DEFAULT_DAILY_CAP = 50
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
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def _now(project: Any) -> dt.datetime:
    return _parse(project.factory.clock.stamp()) or dt.datetime.now(dt.timezone.utc)


def rules(project: Any) -> dict[str, Any]:
    """The project's standing rule for agent actions, with whether it is in force now. No rule is ``strict``."""
    rule = project.read(FILE, None)
    if not isinstance(rule, dict) or not rule.get("max_risk"):
        return {"preset": "strict", "max_risk": None, "active": False, "rule": None,
                "presets": {k: v for k, v in PRESETS.items()}}
    until = _parse(rule.get("until"))
    active = until is None or _now(project) < until
    return {"preset": rule.get("preset") or "custom", "max_risk": rule["max_risk"], "active": active,
            "rule": rule, "approved_today": len(_approved_on(project, _now(project).date(), rule.get("id"))),
            "presets": {k: v for k, v in PRESETS.items()}}


def set_rules(project: Any, *, person: str, persona: str, preset: str | None = None, max_risk: str | None = None,
              agents: list[str] | None = None, targets: list[str] | None = None,
              daily_cap: int | None = None, days: int | None = None, reason: str = "") -> dict[str, Any]:
    """A person sets (or, with ``strict``, ends) the project's standing rule. Signed and in the ledger."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a standing approval is a person's act")
    if preset is not None and preset not in PRESETS:
        raise ValueError(f"preset must be one of {', '.join(PRESETS)}")
    level = PRESETS[preset] if preset is not None else (str(max_risk).strip().lower() if max_risk else None)
    if level is not None and level not in RISKS:
        raise ValueError(f"max_risk must be one of {', '.join(RISKS[:-1])}")
    if level == NEVER_BY_RULE:
        raise ValueError("a critical action is never approved by a rule: it always waits for a person")
    before = project.read(FILE, None)
    if level is None:
        project.write(FILE, None)
        project.log("approval_rules_set", {"preset": "strict", "max_risk": None, "person": person,
                                           "persona": persona, "reason": reason[:400],
                                           "ended": (before or {}).get("id") if isinstance(before, dict) else None})
        return rules(project)
    cap = DEFAULT_DAILY_CAP if daily_cap is None else int(daily_cap)
    if cap < 1:
        raise ValueError("daily_cap is at least 1; to approve nothing by rule, choose the strict preset")
    span = None if days is None else int(days)
    if span is not None and not 1 <= span <= MAX_DAYS:
        raise ValueError(f"days is between 1 and {MAX_DAYS}")
    now = _now(project)
    n = int((before or {}).get("n", 0)) + 1 if isinstance(before, dict) else 1
    rule = {"id": f"AR-{n}", "n": n, "preset": preset or "custom", "max_risk": level,
            "agents": sorted({str(a).strip() for a in (agents or []) if str(a).strip()}),
            "targets": [str(t).strip() for t in (targets or []) if str(t).strip()],
            "daily_cap": cap, "by": person.strip(), "persona": persona,
            "since": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "until": (now + dt.timedelta(days=span)).strftime("%Y-%m-%dT%H:%M:%SZ") if span else None,
            "reason": reason.strip()[:400]}
    project.write(FILE, rule)
    project.log("approval_rules_set", {k: rule[k] for k in ("id", "preset", "max_risk", "agents", "targets",
                                                             "daily_cap", "until")}
                | {"person": person.strip(), "persona": persona, "reason": rule["reason"]})
    return rules(project)


def _approved_on(project: Any, day: dt.date, rule_id: str | None) -> list[dict[str, Any]]:
    from kernel import action_gate
    out = []
    for r in action_gate.list_requests(project):
        d = r.get("decision") or {}
        when = _parse(d.get("at"))
        if d.get("rule") and (rule_id is None or d.get("rule") == rule_id) and when and when.date() == day:
            out.append(r)
    return out


def matching(project: Any, item: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """The standing rule that approves this action now, or None and why not (said on the ask, so the agent and the
    person both see why it waits)."""
    state = rules(project)
    rule = state["rule"]
    if rule is None:
        return None, "no standing rule: every action waits for a person"
    if not state["active"]:
        return None, f"standing rule {rule['id']} ended {rule.get('until')}"
    risk = item.get("risk")
    if risk == NEVER_BY_RULE:
        return None, "a critical action always waits for a person"
    if risk not in RISKS or RISKS.index(risk) > RISKS.index(rule["max_risk"]):
        return None, f"{risk} risk is above standing rule {rule['id']}'s {rule['max_risk']}"
    if rule["agents"] and item.get("agent") not in rule["agents"]:
        return None, f"agent {item.get('agent')} is not named in standing rule {rule['id']}"
    if rule["targets"] and not any(fnmatch.fnmatch(str(item.get("target") or ""), t) for t in rule["targets"]):
        return None, f"target {item.get('target') or '(none)'} matches none of standing rule {rule['id']}'s"
    if state["approved_today"] >= rule["daily_cap"]:
        return None, f"standing rule {rule['id']} reached its {rule['daily_cap']} approvals for today"
    return rule, f"approved by standing rule {rule['id']} ({rule['by']}, up to {rule['max_risk']} risk)"


def _hours(a: dt.datetime | None, b: dt.datetime | None) -> float | None:
    return None if a is None or b is None else round((b - a).total_seconds() / 3600, 2)


def load(project: Any) -> dict[str, Any]:
    """How the approvals on this project are going, and what would ease them. It warns; it never throttles."""
    from kernel import action_gate
    from kernel.canon import Canon
    now = _now(project)
    asks = action_gate.list_requests(project)
    pending = [r for r in asks if r.get("state") == "pending"]
    waits = [h for h in (_hours(_parse(r.get("created")), now) for r in pending) if h is not None]
    decided = [r for r in asks if r.get("decision")]
    by_rule = [r for r in decided if (r.get("decision") or {}).get("rule")]
    by_person = [r for r in decided if not (r.get("decision") or {}).get("rule")]
    quick = [r for r in by_person
             if (h := _hours(_parse(r.get("created")), _parse((r.get("decision") or {}).get("at")))) is not None
             and h * 3600 < 60 and not (r.get("decision") or {}).get("note")]
    try:
        cards = Canon(project).cards()
    except (OSError, KeyError, ValueError):
        cards = []
    state = rules(project)
    advice = []
    oldest = max(waits) if waits else 0.0
    if len(pending) >= QUEUE_WARN or oldest > WAIT_WARN_HOURS:
        advice.append({"kind": "batch", "say": f"{len(pending)} agent actions wait (the oldest {oldest:.1f} h): "
                       "decide the low-risk ones together with Approve selected."})
        if state["rule"] is None:
            advice.append({"kind": "preset", "preset": "balanced",
                           "say": "Most asks are routine? A balanced standing rule approves low-risk actions at once, "
                                  "in your name, and still holds every medium, high and critical one."})
    if by_person and len(quick) * 2 > len(by_person) and len(by_person) >= 4:
        advice.append({"kind": "rubber-stamp", "say": f"{len(quick)} of {len(by_person)} decisions were made in under "
                       "a minute with no note: either look closer or let a standing rule take the routine ones, "
                       "so the ones a person decides get a real look."})
    if len(cards) >= QUEUE_WARN:
        advice.append({"kind": "delegate", "say": f"{len(cards)} cards are open: decide several at once, or delegate "
                       "a kind of card the factory's rules can settle (Delegate, up to a week)."})
    return {"project": project.pid, "pending": len(pending), "oldest_hours": round(oldest, 2),
            "target_hours": WAIT_WARN_HOURS, "open_cards": len(cards), "decided": len(by_person),
            "approved_by_rule": len(by_rule), "quick_decisions": len(quick), "rules": state,
            "warning": bool(advice), "advice": advice}


__all__ = ["PRESETS", "load", "matching", "rules", "set_rules"]
