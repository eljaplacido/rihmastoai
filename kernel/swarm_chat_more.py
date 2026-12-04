"""More of Ask Rihma on the agent swarm (FR-SWM1-AC-18): why an agent is stuck, Connect all across projects, and
holding, resuming or re-running a session, each with its next step from the swarm's real state.

By rule, from kernel/swarm.py (its stuck list and tracker) and the swarm's fixes (kernel/scorecard_swarm.py):

- **why stuck**: "Why is Claude Code stuck on this project, and what do I do?" (the Ask button of the Swarm's stuck
  card), "what is the agent stuck on?", "why did cursor stop?", "why is nothing happening?": for the lane the question
  names, or each stuck item (at most 3), the rule's reason and that item's fix proposed: Connect it
  (``apply_fixes``), Send it live (``nudge_agent``), withdraw it, or answer it in its own window. With nothing stuck it
  says so, naming the lane as the Swarm labels it, and names the oldest open nudge. Only a lane is asked about here
  (a tool, a session or its id, the agents): "why is this card blocked?" or "why did the deploy stop?" stay the
  board's and Destinations' (M-151);
- **connect all**: "connect all my agents", "connect agents on every project", and "connect my agents" with no project
  open: one ``apply_fixes`` per fix across its projects, as the Swarm's Connect all; archived projects are left out;
- **hold, resume, re-run**: proposed as ``hold_session``, ``resume_session`` and ``rerun_lane`` when those operations
  are registered; until then the answer says so and proposes the interim nudge "Stop after this step and wait for
  me". Only an imperative aimed at a session is one ("pause the claude code session", "resume session 1a2b3c4d"):
  "pause the agent" stays the project's Pause, "release ... to the agent" stays Releases.

Every write is a proposal a person confirms, signed. kernel/swarm_chat.py asks this module first.
"""

from __future__ import annotations

import re
from typing import Any

_TOOL = r"(?:claude(?:[ -]?code)?|cursor|codex|open ?code)"
# <who> names a lane, nothing else: a tool, its session (and id), a session id, or the agents as a whole; a card, a
# release or the gate stays the board's and Destinations' question (M-151)
_WHO = (r"(?P<who>(?:the |my )?" + _TOOL + r"(?: session)?(?: [0-9a-f]{8})?|(?:session )?[0-9a-f]{8}(?: session)?|"
        r"(?:the |my |our |this |that )?(?:coding )?agents?)")
# the Swarm's stuck card asks its own question with the lane's key ("claude-code:1a2b3c4d", a pipeline's key)
CARD = r"^why is (?P<who4>[\w:.@/ -]{1,80}?) stuck on this project, and what do I do\b"
STUCK = re.compile(r"\bwhy (?:is|are) " + _WHO + r" (?:still )?(?:stuck|blocked|stalled)\b|\bwhat (?:is|are) "
                   + _WHO.replace("who", "who2") + r" stuck on\b|\bwhy did " + _WHO.replace("who", "who3")
                   + r" stop\b|\bwhy is nothing happening\b", re.I)
STUCK_CARD = re.compile(CARD, re.I)
CONNECT_ALL = re.compile(r"\bconnect (?:all|every)(?: of)? (?:my |our |the )?(?:coding )?agents?\b|"
                         r"\bconnect (?:the |my )?(?:coding )?agents? (?:on|in|across|for) (?:every|all)(?: my)? "
                         r"projects?\b", re.I)


def _lane_verb(verbs: str) -> re.Pattern[str]:
    """An imperative aimed at a session: "<verb> (the) (<tool>) session|lane (<id>)", or "<verb> session <id>"."""
    return re.compile(r"^(?:please |can you |could you )?(?:" + verbs + r") (?:the |my |this )?(?:" + _TOOL
                      + r" )?(?:session|lane)(?: [0-9a-f]{8})?\b(?! token| key| id\b)", re.I)


HOLD = _lane_verb(r"hold|pause")
RESUME = _lane_verb(r"resume|unpause|un-?hold")
RERUN = _lane_verb(r"re-?run")
WRITES = (CONNECT_ALL, HOLD, RESUME, RERUN)
LANE_OPS = (("hold_session", HOLD), ("resume_session", RESUME), ("rerun_lane", RERUN))
RULE_WORDS = {"not_hearing": "a nudge was sent that it cannot hear yet",
              "not_picked_up": "a hand-off was given that nobody picked up",
              "waiting_on_you": "it waits for your answer in its own window",
              "context_high": "its context window is nearly full",
              "failing": "its runs fail"}
INTERIM = "Stop after this step and wait for me."
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}
WHOLE = re.compile(r"^(?:the |my |our |this |that )?(?:coding )?agents?$", re.I)


def _out(text: str, route: str, propose: list | None = None, control: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": propose or [],
            "dropped": [], "sources": ["the agent swarm"], "by": "rule", "matches": ["swarm"]}


def _here(project: Any) -> str:
    return f"#/p/{project.pid}/swarm"


def _tool_of(words: str) -> str | None:
    low = words.lower()
    return next((v for k, v in TOOLS.items() if re.search(rf"\b{k}", low)), None)


def _sid_of(words: str) -> str | None:
    m = re.search(r"\b([0-9a-f]{8})\b", words.lower())
    return m.group(1) if m else None


def _named(stuck: list[dict[str, Any]], who: str) -> list[dict[str, Any]]:
    """The stuck items of the lane the question names; all of them for "the agent" or "my agents"; [] for a lane that
    is named but not stuck."""
    sid, tool, key = _sid_of(who), _tool_of(who), who.strip().lower()
    exact = [s for s in stuck if str(s.get("lane") or "").lower() == key]      # the stuck card's own lane key
    if exact:
        return exact
    if sid:
        return [s for s in stuck if sid in str(s.get("lane") or "")]
    if tool:
        return [s for s in stuck if str(s.get("lane") or "").startswith(tool)]
    return stuck if not who.strip() or WHOLE.match(who.strip()) else []


def _whom(project: Any, who: str) -> str:
    """The lane a question names, as the Swarm labels it ("Cursor", "Claude Code 1a2b3c4d"); "" for the agents."""
    from kernel.agent_sessions import HARNESS_WORDS

    sid, tool = _sid_of(who), _tool_of(who)
    row = _lane(project, who) if sid else None
    if row is not None:
        return f"{row.get('harness_label') or HARNESS_WORDS.get(row['harness'], row['harness'])} {sid}"
    if tool:
        return HARNESS_WORDS.get(tool, tool) + (f" {sid}" if sid else "")
    if sid:
        return f"Session {sid}"
    words = who.strip()
    return "" if not words or WHOLE.match(words) else words[:1].upper() + words[1:]   # a lane key, as asked


def _oldest_open(items: list[dict[str, Any]]) -> str:
    open_ = sorted((t for t in items if t["kind"] in ("nudge", "question") and t["state"] in ("sent", "delivered")),
                   key=lambda t: str(t["at"]))
    if not open_:
        return "No nudge is open."
    t = open_[0]
    since = str(t["at"])[:16].replace("T", " ")
    return f"The oldest open nudge is {t['id']} ({t['title']}), {t['state']} since {since}."


def _fix(factory: Any, project: Any, persona: str, s: dict[str, Any], items: list[dict[str, Any]]
         ) -> tuple[str, list[dict[str, Any]], str | None]:
    """The next step for one stuck item: its tracker fix, or what the person does themselves."""
    from kernel import swarm_chat

    t = next((x for x in items if x["id"] == s.get("item")), None)
    if t is not None and t.get("stalled"):
        said, props, control = swarm_chat._follow_up(factory, project, persona, t)
        return said.replace(" It is stuck: ", " ").strip(), props, control
    if s["rule"] == "waiting_on_you":
        return "Answer it in its own window (your IDE or terminal): it waits for you there.", [], None
    if s["rule"] == "context_high":
        return "Let it finish this step, then start a fresh session from its summary.", [], None
    if s["rule"] == "failing":
        return "Open the failing run on Health and fix its cause.", [], None
    return "", [], None


def why_stuck(factory: Any, project: Any, persona: str, who: str) -> dict[str, Any]:
    from kernel import swarm

    v = swarm.view(project, "24h")
    stuck = _named(v["stuck"], who)
    if not stuck:
        whom = _whom(project, who)
        title = project.meta.get("title") or project.pid
        head = (f"{whom} is not stuck" if whom else "Nothing is stuck") + f" on {title}"
        return _out(f"{head} right now. {v['said']} {_oldest_open(v['tracker'])}", _here(project))
    lines, props, control = [], [], None
    for s in stuck[:3]:
        step, got, ctl = _fix(factory, project, persona, s, v["tracker"])
        lines.append(f"- {s['said']} ({RULE_WORDS.get(s['rule'], s['rule'])}). Next: {step or 'see it on the Swarm.'}")
        props += got
        control = control or ctl
    more = f"\nAnd {len(stuck) - 3} more on the Swarm." if len(stuck) > 3 else ""
    tail = "\nConfirm below, signed." if props else ""
    return _out("Stuck now:\n" + "\n".join(lines) + more + tail, _here(project), props, control)


def connect_all(factory: Any, persona: str) -> dict[str, Any]:
    """Connect all, as the Swarm's: one apply_fixes per fix, across its projects, archived ones left out."""
    from kernel import assistant_ops, scorecard_swarm
    from kernel.project_archive import is_archived

    props, said = [], []
    for fix in scorecard_swarm.provide(factory, None):
        pids = [pid for pid in fix.projects if not is_archived(factory.project(pid))]
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fix.id], "projects": pids}, persona=persona,
                                   summary=f"{fix.title} ({len(pids)} project{'s' if len(pids) != 1 else ''})") \
            if pids else None
        if p:
            props.append(p)
            said.append(f"- {fix.title}: {', '.join(pids)}")
    if not props:
        return _out("Nothing needs connecting: on every project, the coding agents Rihma sees hear a nudge, or none "
                    "works in its folder yet.", "#/agents")
    return _out("Connecting writes Rihma's hooks into each agent's settings in the project's folder, so its sessions "
                "hear a nudge at their next tool call (archived projects are left out):\n" + "\n".join(said)
                + "\nConfirm below, signed once.", "#/agents", props, "fixes_apply")


def _lane(project: Any, q: str) -> dict[str, Any] | None:
    """The session the question names, by its id's start or its tool (the active one first, else the newest)."""
    from kernel import agent_sessions

    rows = agent_sessions.sessions(project)["sessions"]
    sid, tool = _sid_of(q), _tool_of(q)
    mine = [r for r in rows if (sid and str(r["id"]).lower().startswith(sid)) or (not sid and (
        tool is None or r["harness"] == tool))]
    return sorted(mine, key=lambda r: not r.get("active"))[0] if mine else None


def lane_op(factory: Any, project: Any, persona: str, op: str, q: str) -> dict[str, Any]:
    """Hold, resume or re-run a session: the operation when it exists, else the interim nudge (or words)."""
    from kernel import assistant_ops, swarm

    row = _lane(project, q)
    if row is None:
        return _out("No coding agent session is seen on this project to do that to. The Swarm lists the sessions it "
                    "sees.", _here(project))
    word = {"hold_session": "Holding", "resume_session": "Resuming", "rerun_lane": "Re-running"}[op]
    label = f"{row.get('harness_label') or row['harness']} {str(row['id'])[:8]}"
    if op in assistant_ops.OPS:
        p = assistant_ops.proposal(factory, op, {"project": project.pid, "lane": row["lane"]}, persona=persona,
                                   project=project, summary=f"{word} {label}")
        return _out(f"{word} {label}. Confirm below, signed.", _here(project), [p] if p else [], op)
    if op != "hold_session":
        return _out(f"{word} a session from Rihmasto is not available yet. Nudge {label} instead (say \"nudge "
                    f"{label}: ...\"), or do it in its own window.", _here(project), [], "swarm_nudge")
    reach = swarm.reach_for(project, row["harness"], str(row["id"])[:8])
    args = {"project": project.pid, "to": row["harness"], "session": str(row["id"])[:8], "text": INTERIM,
            "kind": "instruct"}
    p = assistant_ops.proposal(factory, "nudge_agent", args, persona=persona, project=project,
                               summary=f"Ask {label} to stop and wait")
    return _out(f"Holding a session is not available yet. Meanwhile I can nudge {label}: \"{INTERIM}\" "
                f"{reach['word']}: {reach['said']} Confirm below, signed.", _here(project), [p] if p else [],
                "swarm_nudge")


def writes(q: str) -> bool:
    """Whether the question asks this module for a write (kernel/swarm_chat.py refuses those on an archived project)."""
    return any(r.search(q) for r in WRITES)


def across(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Connect all across projects: asked so, or asked to connect with no project open."""
    from kernel import swarm_chat

    if CONNECT_ALL.search(q) or (project is None and swarm_chat.CONNECT.search(q)):
        return connect_all(factory, persona)
    return None


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Stuck, hold, resume and re-run on the open project; None when the question is not one of these."""
    if project is None:
        return None
    card = STUCK_CARD.search(q)
    if card:
        return why_stuck(factory, project, persona, card.group("who4"))
    m = STUCK.search(q)
    if m:
        return why_stuck(factory, project, persona, m.group("who") or m.group("who2") or m.group("who3") or "")
    for op, rx in LANE_OPS:
        if rx.search(q):
            return lane_op(factory, project, persona, op, q)
    return None


__all__ = ["CONNECT_ALL", "INTERIM", "STUCK", "across", "answer", "connect_all", "lane_op", "why_stuck", "writes"]
