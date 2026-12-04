"""Ask Rihma about the swarm seen whole (FR-SWV1): what is offline, what failed today, who took a hand-off and when an
agent last checked in, which agents cannot be reached, and the answerers of the swarm's other new parts.

kernel/swarm_chat.py asks ``answer`` first (one line) and ``across`` before it with no project open, and treats
``writes`` as writes on an archived project. Each answer is by rule, from kernel/swarm_plus.py's view:

- "which agents are offline?", "how many agents are offline?": each offline lane with when it was last seen or heard
  and its fix; Take me there opens the Swarm filtered (``#/p/<pid>/swarm?filter=offline``, control swarm_filter);
- "what failed today in the swarm?": each failed, refused or escalated run since the start of today with its record
  (a setup gap is no failure); Take me there opens ``?filter=failed``;
- "who took my hand-off?": the newest hand-off, the session that took it, its heartbeat, and a nudge to it proposed
  (report back on it), or Send it live when no session took it; "when did Claude Code last check in?": its newest
  session's heartbeat from the hook, or that no hook was heard (and how to connect it, in words);
- "which agents can't you reach?": each lane a nudge cannot reach now, with when it was last seen and what a nudge
  does (queued or can't deliver); it proposes nothing: "connect the agents" proposes Connect it.

The rules, snoozes and batches (kernel/swarm_rules_chat.py), what a session knows (kernel/swarm_known_chat.py), token
use and why a session is flagged (kernel/swarm_usage_chat.py), the hand-off graph (kernel/swarm_graph_chat.py) and the
swarm across projects (kernel/swarm_across_chat.py) are asked from here, in that order.
"""

from __future__ import annotations

import re
from typing import Any

OFFLINE = re.compile(r"\b(?:which|what|how many|any|list)\b[^?]{0,30}\b(?:agents?|sessions?)\b[^?]{0,20}\boffline\b|"
                     r"\boffline (?:agents?|sessions?)\b", re.I)
FAILED = re.compile(r"\b(?:what|which)\b[^?]{0,40}\bfail(?:ed|ures?)\b[^?]{0,30}\btoday\b|"
                    r"\bfailures? today\b", re.I)
AGENTISH = re.compile(r"\b(?:swarm|agents?|sessions?|pipelines?|automations?)\b", re.I)
TOOK = re.compile(r"\bwho (?:took|picked up|has) (?:my|the|our) (?:last |latest )?hand-?off\b", re.I)
CHECKIN = re.compile(r"\bwhen did (?P<who>.{1,40}?) last (?:check in|check-in|report in|beat|ping)\b|"
                     r"\blast (?:check-?in|heartbeat) (?:of|from) (?P<who2>.{1,40})", re.I)
SESSION_WHO = re.compile(r"\bsessions?\b|\bagents?\b|\bclaude|\bcursor\b|\bcodex\b|\bopencode\b|\b[0-9a-f]{8}\b", re.I)
UNREACH = re.compile(r"\bwhich (?:agents?|sessions?) (?:can'?t|cannot|can not) (?:you |rihma |rihmasto )?reach\b|"
                     r"\b(?:unreachable|out of reach) (?:agents?|sessions?)\b|"
                     r"\bwhich (?:agents?|sessions?) (?:are )?(?:unreachable|not connected)\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def out(text: str, route: str, propose: list | None = None, control: str | None = None) -> dict[str, Any]:
    from kernel.swarm_chat_more import _out  # the swarm's one answer shape

    return _out(text, route, propose, control)


def here(project: Any, query: str = "") -> str:
    return f"#/p/{project.pid}/swarm" + (f"?{query}" if query else "")


def tool_of(words: str) -> str | None:
    low = (words or "").lower()
    return next((v for k, v in TOOLS.items() if re.search(rf"\b{k}", low)), None)


def sid_of(words: str) -> str | None:
    m = re.search(r"\b([0-9a-f]{8})\b", (words or "").lower())
    return m.group(1) if m else None


def pick_lane(v: dict[str, Any], words: str) -> dict[str, Any] | None:
    """The session lane the words name: its id, or its tool (the active one first, else the newest)."""
    coding = [r for r in v["lanes"] if r.get("band") == "coding" and r.get("session")]
    sid, tool = sid_of(words), tool_of(words)
    if sid:
        return next((r for r in coding if str(r["session"]).lower().startswith(sid)), None)
    mine = [r for r in coding if tool is None or r.get("harness") == tool]
    return sorted(mine, key=lambda r: not r.get("active"))[0] if mine else None


def _view(project: Any, window: str = "24h") -> dict[str, Any]:
    from kernel import swarm_plus

    return swarm_plus.view(project, window)


def _offline_line(r: dict[str, Any]) -> str:
    """One offline lane: when it was last heard or seen, and its next step."""
    heard = (r.get("heartbeat") or {}).get("heard_at")
    active = (f"last active {str(r.get('last_active_at'))[:16].replace('T', ' ')}" if r.get("last_active_at")
              else None)
    when = (r["heartbeat"]["said"] if heard else
            "; ".join(x for x in ((r.get("seen") or {}).get("said"), active) if x) or "never heard")
    fix = (r.get("reach") or {}).get("fix") or {}
    step = "Connect it" if fix.get("kind") == "connect" else "nudge it when it is back" if r.get("session") else \
        "open it on the Swarm"
    return f"- {r['label']}: {when}; {step}."


def offline(project: Any, q: str) -> dict[str, Any]:
    v = _view(project)
    off = [r for r in v["lanes"] if "offline" in (r.get("flags") or [])]
    if not off:
        return out(f"No agent is offline on {project.meta.get('title') or project.pid}: every one was heard in the "
                   "last 30 minutes or is working now.", here(project, "filter=offline"), [], "swarm_filter")
    lines = [f"{len(off)} agent lane(s) offline:", *(_offline_line(r) for r in off[:8]),
             "The Swarm opens filtered to them."]
    return out("\n".join(lines), here(project, "filter=offline"), [], "swarm_filter")


def failed_today(project: Any) -> dict[str, Any]:
    v = _view(project)
    fails = v.get("failures_today") or []
    if not fails:
        return out("Nothing failed today: no run of Rihma's agents, an automation or a check failed, was refused or "
                   "escalated since midnight (UTC). A setup gap is not counted as a failure.",
                   here(project, "filter=failed"), [], "swarm_filter")
    lines = [f"{len(fails)} run(s) failed today:"] + [
        f"- {f['what']} ({f['id']}): {f['outcome']} at {str(f.get('at') or '')[11:16]}" for f in fails[:8]]
    lines.append("Open each on the Swarm's Pipelines lane, or on Health for its cause.")
    return out("\n".join(lines), here(project, "filter=failed"), [], "swarm_filter")


def took(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, swarm_chat

    v = _view(project, "30d")
    hand = next((t for t in v["tracker"] if t.get("kind") == "handoff" and t.get("via") != "run"), None)
    if hand is None:
        return out("No hand-off was given to a coding agent on this project yet.", here(project), [], "swarm_nudge")
    taker = hand.get("taker")
    lane = next((r for r in v["lanes"] if taker and r["key"] == taker["lane"]), None)
    if lane is None:
        props = swarm_chat._send_live(factory, project, persona, hand)
        return out(f"No session took {hand['title']} ({hand['id']}) yet: {hand['steps'][1]['said']}. Send it live "
                   "so the running session reads it.", here(project), props, "swarm_nudge")
    beat = (lane.get("heartbeat") or {}).get("said") or "no hook heard: not connected"
    how = " (inferred)" if taker.get("inferred") else ""
    text = f"Report back on {hand['id']}: what is done, and what is left?"
    p = assistant_ops.proposal(factory, "nudge_agent", {"project": project.pid, "to": lane["harness"],
                                                        "session": str(lane["session"])[:8], "text": text,
                                                        "kind": "ask"},
                               persona=persona, project=project, summary=f"Nudge {lane['label']}")
    return out(f"{lane['label']} took {hand['title']} ({hand['id']}) at {str(taker['at'])[11:16]}{how}; {beat}. "
               f"It is {hand['state']}. To hear from it, I can nudge it: \"{text}\" Confirm below, signed.",
               here(project, f"focus={lane['key']}"), [p] if p else [], "swarm_nudge")


def checkin(project: Any, who: str) -> dict[str, Any]:
    v = _view(project, "7d")
    lane = pick_lane(v, who)
    if lane is None:
        return out(f"No {who.strip() or 'coding agent'} session was seen on this project in the last 7 days.",
                   here(project), [], None)
    beat = lane.get("heartbeat") or {}
    if beat.get("heard_at"):
        said = f"{lane['label']} last checked in {beat['said'][6:]} ({beat.get('event') or 'its hook'})."
    else:
        said = (f"{lane['label']}: no heartbeat, its hook is not connected; its session file was last written "
                f"{str(lane.get('last_active_at'))[:16].replace('T', ' ')}. "
                "Say \"connect the agents\" to hear it live.")
    return out(said, here(project, f"focus={lane['key']}"), [], "swarm_nudge")


def unreachable(project: Any) -> dict[str, Any]:
    from kernel import swarm_seen

    v = _view(project)
    rows = swarm_seen.unreachable(v)
    if not rows:
        return out("Every coding agent Rihma sees on this project hears a nudge.", here(project), [], None)
    lines = [f"{len(rows)} agent lane(s) a nudge cannot reach now:"] + [
        f"- {r['label']}: {r['said'] or 'not seen'}; a nudge {r['delivery']}." for r in rows[:8]]
    lines.append("To connect them, say \"connect the agents\", or press Connect it on the Swarm.")
    return out("\n".join(lines), here(project, "filter=offline"), [], "swarm_filter")


def _own(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    if OFFLINE.search(q):
        return offline(project, q)
    if FAILED.search(q) and AGENTISH.search(q):
        return failed_today(project)
    if TOOK.search(q):
        return took(factory, project, persona)
    m = CHECKIN.search(q)
    who = (m.group("who") or m.group("who2") or "") if m else ""
    if m and SESSION_WHO.search(who):
        return checkin(project, who)
    if UNREACH.search(q):
        return unreachable(project)
    return None


def _parts() -> list[Any]:
    from kernel import swarm_graph_chat, swarm_known_chat, swarm_rules_chat, swarm_usage_chat

    return [swarm_rules_chat, swarm_known_chat, swarm_usage_chat, swarm_graph_chat]


def writes(q: str) -> bool:
    """Whether the question asks for a write here (refused on an archived project)."""
    return any(getattr(m, "writes", lambda _q: False)(q) for m in _parts())


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The swarm's new questions on the open project; None when none of them is asked."""
    if project is None or not q:
        return None
    got = _own(factory, q, project, persona)
    for part in _parts():
        if got is not None:
            break
        got = part.answer(factory, q, project, persona)
    return got


def across(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Every agent across projects (kernel/swarm_across_chat.py): with no project open, or asked across them."""
    from kernel import swarm_across_chat

    return swarm_across_chat.answer(factory, q, project, persona)


def early(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The swarm-view questions tried before broader area answerers (board, graph, health, agentops, connect)."""
    from kernel import archived_state, swarm_chat

    text = (q or "").strip()
    if not text:
        return None
    got = across(factory, text, project, persona)
    if got is not None or project is None:
        return got
    st = archived_state.state(project)
    if st is not None and writes(text):
        return swarm_chat.archived(st, swarm_chat._out("", project), write=True)
    got = answer(factory, text, project, persona)
    return swarm_chat.archived(st, got) if got is not None and st is not None else got


__all__ = ["across", "answer", "early", "out", "pick_lane", "tool_of", "writes"]
