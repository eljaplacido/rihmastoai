"""Ask Rihma about the agent swarm, and nudge any agent from the chat (FR-SWM1, UI and chat parity).

By rule, from the swarm's own read model (kernel/swarm.py), no model needed:

- "what are my agents doing?", "who is working on this?", "is anything stuck?": the swarm in a sentence, then each
  active or recent lane (its tool and session, what it is doing now, whether it hears a nudge), then what needs the
  person, with Take me there on the Swarm;
- "did Claude Code get my question?", "was my nudge delivered?", "I didn't get an answer": the newest nudge or
  hand-off, step by step (sent, delivered to which session by which hook, answered), why it stalled, and its fix
  proposed: Connect it (the swarm's fix, applied through ``apply_fixes``), or the message to copy in;
- "nudge Claude Code: run the full suite", "tell the cursor session to stop": the ``nudge_agent`` operation proposed
  with where it will arrive and when ("It reaches session 31679123 at its next tool call"); the person confirms,
  signed. "withdraw my nudge N-0003" proposes ``withdraw_nudge``.

"ask Claude Code ..." stays the agent channel's (kernel/channel_consult_chat.py); since FR-SWM1 that question is a
nudge too, so it shows in the same tracker. Why an agent is stuck, Connect all and hold or re-run are
kernel/swarm_chat_more.py's (asked first); one named session is kernel/swarm_session_chat.py's. On an archived project
every swarm answer says so first and points at Restore, and nothing is proposed (FR-SWM1-AC-20).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "nudge_agent": ("Nudge a coding agent", "POST", "/api/projects/{pid}/swarm/nudge", ("to", "text"),
                    ("to", "session", "kind", "text"), "swarm_nudge"),
    "withdraw_nudge": ("Withdraw a nudge not yet delivered", "POST", "/api/projects/{pid}/swarm/withdraw", ("nudge",),
                       ("nudge",), "swarm_withdraw"),
}
OPS.update(__import__("kernel.swarm_rules_chat", fromlist=["OPS"]).OPS)   # swarm rules, snoozes, batches (SWV1-AC-5)
_TOOL = r"(?P<tool>claude(?:[ -]?code)?|cursor|codex|open ?code|the (?:coding )?agent|(?:the |my )?(?:\w+ )?session)"
NUDGE = re.compile(r"\b(?:nudge|tell|instruct|ping|message|pyydä|käske)\b\s+" + _TOOL +
                   r"(?:\s+session)?(?:\s+(?P<sess>[0-9a-f]{6,8}))?\s*(?:[:,-]|to\b|that\b)?\s*(?P<text>.{3,})", re.I)
WITHDRAW = re.compile(r"\b(?:withdraw|take back|cancel)\b.{0,30}\b(?:nudge|question|message)\b(?:.*?(?P<id>N-\d{4}))?",
                      re.I)
STATUS = re.compile(r"\bwhat (?:are|is) (?:my|the|our) (?:(?:coding|claude(?:[ -]?code)?|cursor|codex|open ?code) )?"
                    r"(?:agents?|sessions?|swarm) (?:doing|working on|up to)|"
                    r"\bwho is working\b|\bagents? (?:status|swarm)\b|\bswarm\b|\bis (?:any|some)thing stuck\b|"
                    r"\bwhich (?:agents?|sessions?) (?:can|cannot|can'?t) hear\b|\bmitä agentit tekevät\b", re.I)
DELIVERY = re.compile(r"\bdid (?:claude(?: code)?|cursor|codex|the agent|it) (?:get|see|receive|read|hear)\b|"
                      r"\bwas (?:my|the) (?:nudge|question|message|hand-?off) (?:delivered|received|seen|picked up)\b|"
                      r"\bdid(?:n'?t| not) get (?:an )?answer\b|\bno answer from\b|"
                      r"\b(?:nudge|hand-?off) (?:status|state)\b|\bwhere is my (?:nudge|question|hand-?off)\b", re.I)
# Asked to connect them: Swarm's Connect it, proposed; a question about the swarm only reads (SW-swarm-6)
CONNECT = re.compile(r"\b(?:connect|hook up|wire up|yhdistä)\s+(?:the |my |our |its )?(?:coding )?(?:agents?|agentit|"
                     r"claude(?:[ -]?code)?|cursor|codex|(?:agent )?sessions?|swarm)\b|\binstall (?:the )?hooks?\b|"
                     r"\bmake (?:it|them) hear\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def _out(text: str, project: Any, propose: list | None = None, control: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{project.pid}/swarm", "control": control},
            "propose": propose or [], "dropped": [], "sources": ["the agent swarm"], "by": "rule",
            "matches": ["swarm"]}


def _tool(word: str) -> str:
    low = word.lower()
    return next((v for k, v in TOOLS.items() if low.startswith(k)), "coding-agent")


def _lane_line(r: dict[str, Any], now_at: str = "") -> str:
    from kernel.swarm_session_chat import last_did

    doing = r.get("now_doing") or {}
    beat = "; " + (r.get("heartbeat") or {}).get("said", "no heartbeat: not connected").replace(
        "no hook heard", "no heartbeat")      # the hook's last heartbeat (FR-SWV1-AC-2)
    if r.get("active"):
        now = f"now {doing.get('tool')} {doing.get('target') or ''}".rstrip() if doing else "active now"
        title = f" on \"{r['title'][:80]}\"" if r.get("title") else ""
        return f"{r['label']}{title}: {now}; {r['reach']['word'].lower()}{beat}."
    return f"{r['label']}: {last_did(r, None, now_at)}; {r['reach']['word'].lower()}{beat}."   # idle: what it last did


def status(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    from kernel import swarm_plus

    v = swarm_plus.view(project, "24h")
    coding = [r for r in v["lanes"] if r["band"] == "coding" and r.get("session")]
    lines = [v["said"], *filter(None, [_others(project, v)])] + [f"- {_lane_line(r, v['now'])}" for r in coding[:6]]
    if len(coding) > 6:
        lines.append(f"- and {len(coding) - 6} more on the Swarm.")
    for s in v["stuck"][:3]:
        lines.append(f"Needs you: {s['said']}")
    for ghost in [r for r in v["lanes"] if r["band"] == "coding" and not r.get("session") and r.get("off")][:3]:
        lines.append(f"{ghost['label']}: {ghost['off']['note']}.")      # last seen, or waiting for its first heartbeat
    props, said = _offer(factory, project, persona, question)
    lines += [said] if said else []
    from kernel.swarm_session_chat import idle_lines

    lines += [] if project.meta.get("archived") else idle_lines(v)   # how to wake an idle one: words only (AC-19)
    return _out("\n".join(lines), project, props, "fixes_apply" if props else None)


def archived(st: dict[str, Any], got: dict[str, Any], write: bool = False) -> dict[str, Any]:
    """A swarm answer on an archived project (FR-SWM1-AC-20): its archive line first, a reading answer's text after
    it, a write refused; Take me there opens Projects, Archived, where Restore is, and nothing is proposed."""
    said = ("Nothing is sent to its agents or written in its folder while it is archived: restore it first."
            if write else got["answer"])
    again = "To work with its agents again, say \"restore it\" or press Restore."
    return got | {"answer": f"{st['line']}\n{said}\n{again}",
                  "navigate": dict(st["restore"]), "propose": [],
                  "matches": [*got.get("matches", []), "restore_project"]}


def connect(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """"Connect my agents": the swarm's Connect it, proposed (an archived project is answered by ``archived``)."""
    props = _connect(factory, project, persona)
    if not props:
        return _out("Nothing needs connecting here: every coding agent session Rihma sees on this project hears a "
                    "nudge, or none works in its folder yet.", project, [], None)
    return _out("Connecting writes Rihma's hooks into the agent's settings in the project's folder, so the session "
                "hears a nudge at its next tool call. Confirm below.", project, props, "fixes_apply")


def _others(project: Any, v: dict[str, Any]) -> str:
    """The agents that are not coding sessions (FR-PST1): Rihma's cells that ran in the window and agents that posted in
    the agent channel (over MCP), so "who is working on this?" counts what the status line and the Trace count; with
    none in the window, the agents its channel saw before."""
    posts = _posts(project)
    recent = {n: [a for a in ats if a >= str(v["since"])] for n, ats in posts.items()}
    acted = [f"{r['label']} ({r['tail']})" for r in v["lanes"] if r["band"] == "rihma" and r.get("runs")]
    acted += [f"{n} in the agent channel ({len(a)} post{'s' if len(a) != 1 else ''})" for n, a in recent.items() if a]
    if acted:
        return "Other agents worked on it in this window: " + ", ".join(acted) + "."
    if posts:
        return "Agents seen in its channel before: " + ", ".join(f"{n} (last post {max(a)[:10]})"
                                                                 for n, a in posts.items()) + "."
    return ""


def _posts(project: Any) -> dict[str, list[str]]:
    """When each agent posted in the project's agent channel, by its name."""
    from kernel import agent_channel as ch

    posts: dict[str, list[str]] = {}
    for m in ch.read(project).get("messages") or []:
        if m["author"]["kind"] == "agent":
            posts.setdefault(str(m["author"]["name"]), []).append(str(m["at"]))
    return posts


def _offer(factory: Any, project: Any, persona: str, question: str) -> tuple[list[dict[str, Any]], str | None]:
    """A reading question gets its answer and says how to connect; the write is proposed only when the question
    asks for it (SW-swarm-6). An archived project gets none: it is read-only until restored."""
    if project.meta.get("archived"):
        return [], None
    if CONNECT.search(question or ""):
        props = _connect(factory, project, persona)
        return props, "Rihma can connect them so they hear you: confirm below." if props else None
    from kernel import scorecard_swarm

    fixes = scorecard_swarm.provide(factory, project)[:1]
    return [], (f"To let them hear a nudge: {fixes[0].title} (say \"connect the agents\", or press Connect it on the "
                "Swarm)." if fixes else None)


def _connect(factory: Any, project: Any, persona: str) -> list[dict[str, Any]]:
    """The swarm's Connect it fix for this project, as an apply_fixes proposal (none when nothing needs it, and none
    on an archived project: nothing is written into a read-only project's folder)."""
    from kernel import assistant_ops, scorecard_swarm
    from kernel.project_archive import is_archived

    if is_archived(project):
        return []
    out = []
    for fix in scorecard_swarm.provide(factory, project)[:1]:
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fix.id], "projects": [project.pid]},
                                   persona=persona, project=project, summary=fix.title)
        if p:
            out.append(p)
    return out


HANDED = re.compile(r"hand-?off|handed|brief", re.I)


def _send_live(factory: Any, project: Any, persona: str, t: dict[str, Any]) -> list[dict[str, Any]]:
    """A copied hand-off nobody picked up, sent live as a nudge pointing at its brief."""
    from kernel import assistant_ops

    change = f" for {t['change']}" if t.get("change") else ""
    how = f"`rihmasto handoff {project.pid}" + (f" --change {t['change']}" if t.get("change") else "") + "`"
    text = (f"Pick up the work handed to you in {t['id']}{change}: read its brief with rihma_handoff over MCP, or "
            f"{how}, then report back in the agent channel.")
    p = assistant_ops.proposal(factory, "nudge_agent", {"project": project.pid, "to": t.get("to") or "claude-code",
                                                         "text": text, "kind": "instruct"},
                               persona=persona, project=project, summary=f"Send {t['id']} live")
    return [p] if p else []


def _follow_up(factory: Any, project: Any, persona: str, t: dict[str, Any]) -> tuple[str, list, str | None]:
    """Why an item is stuck, the fix proposed for it and the control it is on."""
    if not t.get("stalled"):
        return "", [], None
    said = f" It is stuck: {t['stalled']['why']}."
    kind = (t["stalled"].get("fix") or {}).get("kind")
    if kind == "connect":
        props = _connect(factory, project, persona)
        return said, props, "fixes_apply" if props else None
    if kind == "send_live":
        return said, _send_live(factory, project, persona, t), "swarm_nudge"
    if t["kind"] == "nudge":
        said += f" Copy it into the session yourself, or withdraw it (\"withdraw my nudge {t['id']}\")."
    return said, [], None


def delivery(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    from kernel import swarm

    items = swarm.view(project, "30d")["tracker"]
    if not items:
        return _out("Nothing was sent to a coding agent on this project yet. Nudge any lane on the Swarm, or say "
                    "\"nudge Claude Code: <what to do>\".", project, [], "swarm_nudge")
    kinds = ("handoff",) if HANDED.search(question) else ("nudge", "question")
    t = next((x for x in items if x["kind"] in kinds), items[0])
    steps = "; ".join(f"{s['word']}: {s['said']}" + (f" at {str(s['at'])[11:16]}" if s.get("at") else "")
                      for s in t["steps"])
    more, props, control = _follow_up(factory, project, persona, t)
    return _out(f"{t['title']} ({t['id']}) is {t['state']}. {steps}.{more}", project, props, control)


def nudge_proposal(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    from kernel import assistant_ops, swarm

    to = _tool(m.group("tool"))
    text = m.group("text").strip().strip("\"'")
    kind = "ask" if text.endswith("?") else "instruct"
    args = {"project": project.pid, "to": to, "text": text, "kind": kind}
    if m.group("sess"):
        args["session"] = m.group("sess").lower()
    reach = swarm.reach_for(project, to, args.get("session"))
    p = assistant_ops.proposal(factory, "nudge_agent", args, persona=persona, project=project,
                               summary=f"Nudge {reach['target']}")
    from kernel.swarm_seen import delivery_word  # queued, or can't deliver until connected (FR-SWV1-AC-7)

    said = (f"I will send this to {reach['target']}, signed by you: \"{text}\". {reach['word']}: {reach['said']} "
            f"Delivery: {delivery_word(reach)}. You will see it go from sent to delivered to answered on the Swarm.")
    return _out(said + " Confirm below.", project, [p] if p else [], "swarm_nudge")


def _writes(q: str) -> bool:
    """Whether a question asks the swarm to write (an archived project then takes none)."""
    from kernel import swarm_chat_more, swarm_more_chat

    return bool(WITHDRAW.search(q) or NUDGE.search(q) or CONNECT.search(q) or swarm_chat_more.writes(q)
                or swarm_more_chat.writes(q))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import archived_state
    from kernel import swarm_chat_more as more
    from kernel import swarm_more_chat as view_more  # the swarm seen whole (FR-SWV1, FR-SWM2)

    q = (question or "").strip()
    got = (more.across(factory, q, project, persona) or view_more.across(factory, q, project, persona)) if q else None
    if got is not None or project is None or not q:
        return got
    st = archived_state.state(project)
    if st is not None and _writes(q):
        return archived(st, _out("", project), write=True)
    got = (view_more.answer(factory, q, project, persona) or more.answer(factory, q, project, persona)
           or _answer(factory, q, project, persona))
    return archived(st, got) if got is not None and st is not None else got


def _answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    w = WITHDRAW.search(q)
    if w:
        from kernel import assistant_ops, nudge

        nid = w.group("id") or next((n["id"] for n in nudge.listed(project) if n["state"] == "sent"), None)
        if not nid:
            return _out("No nudge waits to be delivered here, so there is nothing to withdraw.", project)
        p = assistant_ops.proposal(factory, "withdraw_nudge", {"project": project.pid, "nudge": nid},
                                   persona=persona, project=project)
        return _out(f"{nid} is taken back before any agent reads it. Confirm below.", project, [p] if p else [],
                    "swarm_withdraw")
    m = NUDGE.search(q)
    if m:
        return nudge_proposal(factory, project, persona, m)
    if CONNECT.search(q):
        return connect(factory, project, persona)
    if DELIVERY.search(q):
        return delivery(factory, project, persona, q)
    from kernel import swarm_session_chat

    one = swarm_session_chat.answer(factory, project, persona, q)   # one named session, or the idle ones (AC-19)
    if one is not None:
        return one
    if STATUS.search(q):
        return status(factory, project, persona, q)
    return None


__all__ = ["OPS", "answer", "archived", "delivery", "status"]
