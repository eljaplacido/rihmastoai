"""Ask Rihma to quiet, snooze and batch the swarm's Needs you (FR-SWV1-AC-5), by rule and always as a proposal.

- "stop flagging context warnings on this project", "quiet waiting-on-you for Cursor for a week", "don't tell me
  about failing runs on every project": ``set_swarm_rule`` proposed with what it quiets and where (this project, or
  every project: platform-wide) and until when;
- "remove swarm rule SR-2": ``remove_swarm_rule``;
- "snooze what needs me": ``swarm_batch`` snooze of every Needs you item for a day;
- "withdraw all stalled nudges": ``swarm_batch`` withdraw of each nudge not yet delivered;
- "apply all the swarm fixes": ``apply_fixes`` with every swarm fix of the project, one confirmation;
- "which swarm rules are on?": a read, each rule with its scope (platform-wide or this project), what it quiets
  and until when; nothing proposed.

``OPS`` joins kernel/swarm_chat.py's (so kernel/assistant_ops.py needs no edit). A person confirms each, signed.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "set_swarm_rule": ("Quiet a kind of swarm warning", "POST", "/api/projects/{pid}/swarm/rules", ("kind",),
                       ("kind", "match", "scope", "days", "threshold"), "swarm_rule"),
    "remove_swarm_rule": ("Remove a swarm rule", "POST", "/api/projects/{pid}/swarm/rules/remove", ("rule",),
                          ("rule",), "swarm_rule_remove"),
    "swarm_batch": ("Act on many swarm items at once", "POST", "/api/projects/{pid}/swarm/attention", ("action",),
                    ("action", "items", "hours"), "swarm_batch"),
}
QUIET = re.compile(r"\b(?:stop (?:flagging|showing|warning (?:me )?about)|quiet(?:en)?|mute|silence|"
                   r"don'?t (?:flag|tell me about|warn me about))\b", re.I)
KIND_WORDS = (("context_high", r"context"), ("waiting_on_you", r"waiting"), ("not_picked_up", r"hand-?offs?|picked up"),
              ("not_hearing", r"not hear|can'?t hear|nudges?"), ("failing", r"fail"))
PLATFORM = re.compile(r"\b(?:every|all|each) projects?\b|\beverywhere\b|\bplatform[- ]wide\b", re.I)
REMOVE = re.compile(r"\b(?:remove|delete|drop|lift|undo)\b.{0,30}?\b(?P<id>SR-P?\d{1,4})\b", re.I)
SNOOZE = re.compile(r"\bsnooze\b.{0,40}\b(?:needs? (?:me|you)|swarm|stuck|items?|all|everything)\b", re.I)
WITHDRAW_ALL = re.compile(r"\bwithdraw (?:all|every)(?: of)?(?: the| my)? (?:stalled |open |undelivered )?"
                          r"nudges?\b", re.I)
APPLY_ALL = re.compile(r"\bapply (?:all|every)(?: of)? (?:the )?swarm fix(?:es)?\b|"
                       r"\bfix everything in the swarm\b", re.I)
READ_RULES = re.compile(r"\bwhich (?:swarm|attention|swarm attention) rules? (?:are )?(?:on|active|set)\b|"
                        r"\bswarm rules\b|\bwhat (?:is|are) (?:quieted|snoozed)\b", re.I)
SWARMISH = re.compile(r"\b(?:swarm|agents?|sessions?|context|waiting|nudges?|hand-?offs?|fail\w*|warnings?|"
                      r"flag\w*|cursor|claude|codex)\b", re.I)
WRITES = (REMOVE, SNOOZE, WITHDRAW_ALL, APPLY_ALL)


def _kind(q: str) -> str | None:
    return next((k for k, rx in KIND_WORDS if re.search(rx, q, re.I)), None)


def _days(q: str) -> int:
    m = re.search(r"\bfor (?:(?P<n>\d{1,2})|a|one) ?(?P<unit>days?|weeks?|months?)\b", q, re.I)
    if not m:
        return 30
    n = int(m.group("n") or 1)
    return min(90, n * {"d": 1, "w": 7, "m": 30}[m.group("unit")[0].lower()])


def writes(q: str) -> bool:
    return bool(any(rx.search(q) for rx in WRITES) or (QUIET.search(q) and _kind(q) and SWARMISH.search(q)))


def _more() -> Any:
    from kernel import swarm_more_chat

    return swarm_more_chat


def read_rules(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import swarm_attention as sa

    got = sa.rules(factory, project)
    lines = [got["said"]]
    for r in got["platform"] + got["project"]:
        lines.append(f"- {r['id']} ({'platform-wide, every project' if r['scope'] == 'platform' else 'this project'}): "
                     f"{sa.KINDS[r['kind']]} quieted for {r['match']} until {r['until'][:10]}, set by {r['by']}.")
    if got["snoozed"]:
        lines.append(f"{len(got['snoozed'])} item(s) snoozed.")
    lines.append("Each is listed on the Swarm under Needs you, with Undo.")
    return _more().out("\n".join(lines), _more().here(project), [], "swarm_rule")


def quiet(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import assistant_ops
    from kernel import swarm_attention as sa

    kind = _kind(q)
    if kind is None:
        return None
    tool = _more().tool_of(q)
    scope = "platform" if PLATFORM.search(q) else "project"
    args = {"project": project.pid, "kind": kind, "match": f"tool:{tool}" if tool else "any", "scope": scope,
            "days": _days(q)}
    p = assistant_ops.proposal(factory, "set_swarm_rule", args, persona=persona, project=project,
                               summary=f"Quiet {sa.KINDS[kind]}")
    who = f" from {tool}" if tool else ""
    text = (f"This quiets {sa.KINDS[kind]}{who} {sa.where_said(scope)} for {args['days']} days. The agents stay on "
            "the Swarm, and what it quiets is listed under Needs you with Undo. Confirm below, signed.")
    return _more().out(text, _more().here(project), [p] if p else [], "swarm_rule")


def _batch(factory: Any, project: Any, persona: str, action: str, items: list[str], said: str) -> dict[str, Any]:
    from kernel import assistant_ops

    if not items:
        return _more().out(said, _more().here(project), [], "swarm_batch")
    args = {"project": project.pid, "action": action, "items": items}
    if action == "snooze":
        args["hours"] = 24
    p = assistant_ops.proposal(factory, "swarm_batch", args, persona=persona, project=project)
    return _more().out(f"{said} Confirm below, signed once.", _more().here(project), [p] if p else [], "swarm_batch")


def snooze_all(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    v = _more()._view(project)
    items = [str(s.get("item") or s.get("lane")) for s in v["stuck"]]
    said = (f"Snoozing {len(items)} item(s) that need you for a day: " + "; ".join(s["said"] for s in v["stuck"][:3])
            + "." if items else "Nothing needs you now, so there is nothing to snooze.")
    return _batch(factory, project, persona, "snooze", items, said)


def withdraw_all(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import nudge

    items = [n["id"] for n in nudge.listed(project) if n["state"] == "sent"]
    said = (f"Withdrawing {len(items)} nudge(s) not yet delivered ({', '.join(items[:6])}): no agent will read them."
            if items else "No nudge waits to be delivered here, so there is nothing to withdraw.")
    return _batch(factory, project, persona, "withdraw", items, said)


def apply_all(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, scorecard_swarm

    fixes = scorecard_swarm.provide(factory, project)
    if not fixes:
        return _more().out("No swarm fix waits on this project: every agent Rihma sees hears a nudge.",
                           _more().here(project), [], "fixes_apply")
    p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [f.id for f in fixes], "projects": [project.pid]},
                               persona=persona, project=project, summary=f"{len(fixes)} swarm fix(es)")
    return _more().out("Applying the swarm's fixes: " + "; ".join(f.title for f in fixes) + ". Confirm below, signed "
                       "once.", _more().here(project), [p] if p else [], "fixes_apply")


def remove(factory: Any, project: Any, persona: str, rid: str) -> dict[str, Any]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, "remove_swarm_rule", {"project": project.pid, "rule": rid.upper()},
                               persona=persona, project=project)
    return _more().out(f"Removing {rid.upper()}: what it quieted shows again. Confirm below, signed.",
                       _more().here(project), [p] if p else [], "swarm_rule")


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    m = REMOVE.search(q)
    if m:
        return remove(factory, project, persona, m.group("id"))
    if READ_RULES.search(q):
        return read_rules(factory, project)
    if WITHDRAW_ALL.search(q):
        return withdraw_all(factory, project, persona)
    if APPLY_ALL.search(q):
        return apply_all(factory, project, persona)
    if SNOOZE.search(q):
        return snooze_all(factory, project, persona)
    if QUIET.search(q) and SWARMISH.search(q):
        return quiet(factory, project, persona, q)
    return None


__all__ = ["OPS", "answer", "writes"]
