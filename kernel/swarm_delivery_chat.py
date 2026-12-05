"""Ask Rihma to hand off into a running session, send a nudge again, read its answer or reply to it (FR-SWM2-AC-5/6).

By rule, from the swarm's records (kernel/handoff_live.py, kernel/nudge_track.py, kernel/nudge.py), no model needed:

- "hand off T-002 into the running Claude Code session", "send the hand-off into session 1a2b3c4d": the sessions it
  can go into, each with whether it hears you, and ``handoff_session`` proposed for the one named (or the newest active
  one); the person confirms, signed. No session running: what to do instead (hand it off by copy, or start one);
- "send N-0003 again", "resend my nudge": ``resend_nudge`` proposed for the one named, or the newest one that may be
  sent again (withdrawn, never delivered, or delivered and unanswered for 30 minutes); none: why not;
- "what did Claude Code answer?", "read the answer to N-0003": the agent's answer in its words, with who and when,
  and Take me there opens it in the channel;
- "reply to N-0003: <words>", "answer Claude Code: <words>": ``reply_nudge`` proposed, threaded under its answer and
  sent to the session that answered.

On an archived project each says so first and proposes nothing (kernel/swarm_chat.py ``archived``).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "handoff_session": ("Hand off into a running session", "POST", "/api/projects/{pid}/swarm/handoff",
                        ("to", "session"), ("to", "session", "change"), "handoff_session"),
    "resend_nudge": ("Send a nudge again", "POST", "/api/projects/{pid}/swarm/resend", ("nudge",),
                     ("nudge", "session"), "swarm_resend"),
    "reply_nudge": ("Reply to an agent's answer", "POST", "/api/projects/{pid}/swarm/reply", ("nudge", "text"),
                    ("nudge", "text"), "swarm_reply"),
}
_TOOL = r"(?P<tool>claude(?:[ -]?code)?|cursor|codex|open ?code)"
INTO = re.compile(r"\b(?:hand(?:[ -]?off)?|send|give|deliver)\b.{0,60}?\b(?:into|to)\s+(?:the\s+|a\s+|my\s+)?"
                  r"(?:running\s+|live\s+|open\s+)?(?:" + _TOOL + r"\s+)?session\b(?:\s+(?P<sess>[0-9a-f]{6,8}))?",
                  re.I)
RESEND = re.compile(r"\b(?:send|ask)\b.{0,30}\bagain\b|\bresend\b|\bre-send\b", re.I)
READ = re.compile(r"\bwhat\s+did\s+(?:" + _TOOL + r"|the agent|it)\s+(?:answer|reply|say)\b|"
                  r"\b(?:read|show)\s+(?:me\s+)?(?:the\s+)?(?:agent'?s\s+)?(?:answer|reply)\b", re.I)
REPLY = re.compile(r"\b(?:reply|respond|answer)\s+(?:to\s+)?(?:(?P<id>N-\d{4,6})|" + _TOOL +
                   r"|the agent|its answer)\s*[:,-]\s*(?P<text>.{3,})", re.I)
NID = re.compile(r"\bN-\d{4,6}\b", re.I)
ASK_ID = re.compile(r"\bAK-\d{1,6}\b", re.I)
TASK = re.compile(r"\b(?:T-\d{1,6}|C-\d{4,6})\b", re.I)
SESS = re.compile(r"\bsession\s+(?P<sess>[0-9a-f]{6,8})\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def _out(text: str, project: Any, propose: list | None = None, control: str | None = None,
         route: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route or f"#/p/{project.pid}/swarm", "control": control},
            "propose": propose or [], "dropped": [], "sources": ["the agent swarm"], "by": "rule",
            "matches": ["swarm_delivery"]}


def _tool(word: str | None) -> str | None:
    low = str(word or "").lower()
    return next((v for k, v in TOOLS.items() if low.startswith(k)), None) if low else None


def _act(factory: Any, project: Any, persona: str, op: str, args: dict[str, Any], summary: str) -> list:
    """One signed proposal of ``op`` for Ask Rihma's confirm button (none when it is not this persona's)."""
    from kernel import assistant_ops

    return [p for p in (assistant_ops.proposal(factory, op, {"project": project.pid, **args}, persona=persona,
                                               project=project, summary=summary),) if p]


def _none_to_take(project: Any, sess: str, task: re.Match[str] | None) -> dict[str, Any]:
    if sess:
        return _out(f"No session {sess} that can hear you is seen on this project. Choose one on the Swarm, or "
                    "hand it off by copy (Hand it to a coding agent).", project, [], "handoff_session")
    named = task.group(0).upper() if task else "the next task"
    return _out("No coding agent session is running on this project now, so nothing can take the hand-off live. "
                f"Start a session in the project's folder, or hand it off by copy: say \"hand off {named} to Claude "
                "Code\".", project, [], "handoff_session")


def _label(s: dict[str, Any]) -> str:
    return f"{s['harness_label'] or s['harness']} {s['short']}"


def _offer(pick: dict[str, Any], rows: list[dict[str, Any]], change: str | None) -> str:
    """What the proposal says: the session it goes into, whether it hears you, and the other sessions."""
    others = [f"{_label(s)} ({s['reach']['word']})" for s in rows if s is not pick]
    title = f" ({pick['title']})" if pick.get("title") else ""
    return (f"I will send the hand-off brief{' of ' + change if change else ''} into "
            f"{pick['harness_label'] or pick['harness']} session {pick['short']}{title}, "
            f"signed by you. {pick['reach']['word']}: {pick['reach']['said']}"
            + (f" Other sessions: {'; '.join(others[:4])}." if others else "")
            + " Confirm below; its tracker shows sent, delivered, Seen and answered.")


def into_session(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> dict[str, Any]:
    from kernel import handoff_live

    rows = [s for s in handoff_live.sessions(project, _tool(m.group("tool")))
            if (s["reach"] or {}).get("level") != "unreachable"]
    sess = (m.group("sess") or "").lower()
    pick = next((s for s in rows if (s["short"] == sess[:8] if sess else s.get("active"))), None)
    task = TASK.search(q)
    if pick is None:
        return _none_to_take(project, sess, task)
    args = {"to": pick["harness"], "session": pick["short"], **({"change": task.group(0).upper()} if task else {})}
    said = _offer(pick, rows, args.get("change"))
    return _out(said, project, _act(factory, project, persona, "handoff_session", args,
                                    f"Hand off into {pick['harness']} {pick['short']}"), "handoff_session")


def resend(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import nudge, nudge_track

    if ASK_ID.search(q):
        return None
    named = NID.search(q)
    if not named and not re.search(r"\b(nudge|question|message|it)\b", q, re.I):
        return None
    rows = nudge.listed(project)
    now = project.factory.clock.stamp()
    if named:
        n = next((x for x in rows if x["id"] == named.group(0).upper()), None)
        if n is None:
            return _out(f"There is no nudge {named.group(0).upper()} on this project.", project)
    else:
        n = next((x for x in rows if nudge_track.can_resend(x, now)), None)
        if n is None:
            return _out("No nudge here needs sending again: each was answered, or is waiting less than "
                        f"{nudge_track.RESEND_MIN} minutes since it was delivered.", project, [], "swarm_resend")
    why = nudge_track.can_resend(n, now)
    if why is None:
        state = "answered" if n.get("answer") else n["state"]
        return _out(f"{n['id']} is {state}; it is sent again once withdrawn, never delivered, or delivered and not "
                    f"answered for {nudge_track.RESEND_MIN} minutes.", project, [], "swarm_resend")
    sm = SESS.search(q)
    args = {"nudge": n["id"], **({"session": sm.group("sess").lower()} if sm else {})}
    dest = f" to session {args['session']}" if "session" in args else ""
    return _out(f"{n['id']} to {n['target']}: {why}. I will send it again{dest} as a new nudge, signed by you. "
                "Confirm below.",
                project, _act(factory, project, persona, "resend_nudge", args, f"Send {n['id']} again{dest}"),
                "swarm_resend")


def _answered(project: Any, q: str, tool: str | None) -> dict[str, Any] | None:
    from kernel import nudge

    named = NID.search(q)
    rows = [n for n in nudge.listed(project) if n.get("answer")]
    if named:
        return next((n for n in rows if n["id"] == named.group(0).upper()), None)
    return next((n for n in rows if tool is None or n["to"] == tool), None)


def read(project: Any, q: str, m: re.Match[str]) -> dict[str, Any] | None:
    from kernel import agent_channel as ch

    if ASK_ID.search(q):
        return None
    tool = _tool(m.group("tool"))
    if not (NID.search(q) or tool or re.search(r"\b(?:nudge|agents?)\b", q, re.I)):
        return None
    n = _answered(project, q, tool)
    if n is None:
        return _out("No nudge on this project has an answer yet. Its tracker on the Swarm shows where each one is.",
                    project, [], "swarm_reply")
    ans = n["answer"]
    try:
        msg = ch.get(project, str(ans.get("id")))
    except ch.ChannelRefused:
        msg = {}
    text = str(msg.get("text") or "")[:1200]
    return _out(f"{n['target']} answered {n['id']} at {str(ans.get('at'))[11:16]}: \"{text}\". Reply to it here "
                f"(\"reply to {n['id']}: ...\") or on the Swarm.", project, [], "swarm_reply",
                f"#/p/{project.pid}/agents/{ans.get('id')}")


def reply(factory: Any, project: Any, persona: str, q: str, m: re.Match[str]) -> dict[str, Any]:
    n = _answered(project, q, _tool(m.group("tool")))
    if n is None:
        return _out("There is no answer to reply to yet: wait for it, or send the nudge again.", project, [],
                    "swarm_reply")
    text = m.group("text").strip().strip("\"'")
    return _out(f"I will reply to {n['target']}'s answer to {n['id']}, threaded under it and sent to the session that "
                f"answered, signed by you: \"{text}\". Confirm below.", project,
                _act(factory, project, persona, "reply_nudge", {"nudge": n["id"], "text": text},
                     f"Reply to {n['id']}'s answer"), "swarm_reply")


def _writes(q: str) -> bool:
    return bool(INTO.search(q) or REPLY.search(q) or (RESEND.search(q) and NID.search(q)))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import archived_state, swarm_chat

    q = " ".join(str(question or "").split())
    if project is None or project.pid.startswith("_") or not q:
        return None
    st = archived_state.state(project)
    if st is not None and _writes(q):
        return swarm_chat.archived(st, _out("", project), write=True)
    got = _answer(factory, project, persona, q)
    return swarm_chat.archived(st, got) if got is not None and st is not None else got


def _answer(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    m = INTO.search(q)
    if m:
        return into_session(factory, project, persona, m, q)
    m = REPLY.search(q)
    if m:
        return reply(factory, project, persona, q, m)
    if RESEND.search(q):
        return resend(factory, project, persona, q)
    m = READ.search(q)
    if m:
        return read(project, q, m)
    return None


__all__ = ["OPS", "answer"]
