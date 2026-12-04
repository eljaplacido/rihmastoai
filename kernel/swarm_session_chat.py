"""Ask Rihma about one coding agent session (FR-SWM1-AC-19): what it is doing, or what it last did and what is open.

By rule, from the swarm's own lanes (kernel/swarm.py) and the session's record (kernel/agent_sessions.py):

- "what is session 31679123 doing?", "what did the claude session last do?": that lane's state, what it last did
  ("idle since 14:02; last did Edit app/main.py on "Fix login"; 3 to-dos open"), whether it hears a nudge, and a
  ``nudge_agent`` to that session proposed with prefilled words the person confirms, signed, or replaces by saying
  "nudge <label>: <their words>";
- "which sessions are idle?": each idle session with what it last did, a nudge proposed for those with open to-dos.

Only a question about a session's state is one: "how do I start a claude session?" stays the next steps' and "is the
cursor session connected?" the swarm overview's (M-315).

On an archived project nothing is proposed (kernel/swarm_chat.py says it is archived and how to restore it).
"""

from __future__ import annotations

import re
from typing import Any

SESSION = re.compile(r"\bsession\s+(?P<sid>[0-9a-f]{6,8})\b|\b(?P<sid2>[0-9a-f]{8})\b[^?.!]{0,20}\bsession\b|"
                     r"\b(?P<tool>claude(?:[ -]?code)?|cursor|codex|open ?code)(?:'s)? session\b(?!s)", re.I)
ASKED = re.compile(r"\b(?:what|did|doing|up to|last|status|idle|stuck|show|tell me about)\b", re.I)
STARTING = re.compile(r"\b(?:start|starting|open|launch|begin|create|new|connect(?:ed|ing)?)\b", re.I)
IDLE = re.compile(r"\bwhich (?:of my |coding )?(?:agent )?sessions? (?:are|is) idle\b|\bidle sessions?\b|"
                  r"\b(?:any|which) sessions? (?:sitting )?idle\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}
MAX_IDLE = 3


def _hhmm(at: Any, now: str) -> str:
    s = str(at or "")
    return s[11:16] if s[:10] == str(now)[:10] else s[:16].replace("T", " ")


def last_did(lane: dict[str, Any], row: dict[str, Any] | None = None, now: str = "") -> str:
    """What a session last did, in words: idle since when, its last tool and target on its title (or, for a tool
    that records less, its last prompt and the files it touched), and how many to-dos are open."""
    row = row or {}
    bits = [] if lane.get("active") else [f"idle since {_hhmm(lane.get('last_active_at'), now)}"
                                         if lane.get("last_active_at") else "idle"]
    bits.append(_did(lane, row))
    n = int(lane.get("todos_open") or 0)
    if n:
        bits.append(f"{n} to-do{'s' if n != 1 else ''} open")
    return "; ".join(bits)


def _did(lane: dict[str, Any], row: dict[str, Any]) -> str:
    """Its last tool and target on its title; else the files it touched, or its last prompt; else not recorded."""
    doing, title = lane.get("now_doing") or {}, lane.get("title") or row.get("last_prompt")
    on = f" on \"{str(title)[:80]}\"" if title else ""
    files = [str(f) for f in row.get("files_touched") or []][:3]
    if doing:
        return f"last did {doing.get('tool')} {doing.get('target') or ''}".rstrip() + on
    if files:
        return f"last touched {', '.join(files)}{on}"
    return f"last asked \"{str(title)[:80]}\"" if title else "what it last did is not recorded"


def _rows(project: Any) -> dict[str, dict[str, Any]]:
    """The sessions' own records by lane key (their to-dos, last prompt and files touched)."""
    from kernel import agent_sessions

    try:
        return {s["lane"]: s for s in agent_sessions.sessions(project)["sessions"]}
    except (OSError, ValueError, KeyError):
        return {}


def _first_open(row: dict[str, Any]) -> str | None:
    return next((str(t.get("content")) for t in row.get("todos") or []
                 if t.get("status") in ("in_progress", "pending") and t.get("content")), None)


def prefill(lane: dict[str, Any], row: dict[str, Any]) -> str:
    """The nudge's words, for the person to confirm or replace with their own."""
    what = _first_open(row) or lane.get("title") or row.get("last_prompt") or "the work you were on"
    return f"Carry on with {str(what)[:160]}, or say in the agent channel what blocks you."


def _nudge(factory: Any, project: Any, persona: str, lane: dict[str, Any], row: dict[str, Any]) -> dict | None:
    from kernel import assistant_ops

    args = {"project": project.pid, "to": lane["harness"], "session": str(lane["session"])[:8],
            "text": prefill(lane, row), "kind": "instruct"}
    return assistant_ops.proposal(factory, "nudge_agent", args, persona=persona, project=project,
                                  summary=f"Nudge {lane['label']}")


def _tool(m: re.Match[str]) -> str:
    """The harness the question names ("claude-code", "cursor"), or "" when it names a session id."""
    return TOOLS.get(next((k for k in TOOLS if (m.group("tool") or "").lower().startswith(k)), ""), "")


def _pick(coding: list[dict[str, Any]], m: re.Match[str]) -> list[dict[str, Any]]:
    sid = (m.group("sid") or m.group("sid2") or "").lower()
    if sid:
        return [r for r in coding if str(r["session"]).lower().startswith(sid)]
    tool = _tool(m)
    newest = sorted((r for r in coding if r.get("harness") == tool), key=lambda r: str(r.get("last_active_at") or ""),
                    reverse=True)
    return sorted(newest, key=lambda r: not r.get("active"))[:1]          # the active one, else the newest


def _out(text: str, project: Any, propose: list, lane: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{project.pid}/swarm", "control": "swarm_nudge"},
            "propose": propose, "lane": lane, "dropped": [], "sources": ["the agent swarm"], "by": "rule",
            "matches": ["swarm", "swarm_nudge"]}


def _one(factory: Any, project: Any, persona: str, v: dict[str, Any], lane: dict[str, Any],
         rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    row = rows.get(lane["key"]) or {}
    state = "active now" if lane.get("active") else "not active"
    p = _nudge(factory, project, persona, lane, row)
    text = (f"{v['said']}\n{lane['label']} is {state}: {last_did(lane, row, v['now'])}. "
            f"{lane['reach']['word']}: {lane['reach']['said']}")
    if p:
        text += (f"\nTo send it on, I prefilled a nudge: \"{p['args']['text']}\" Confirm it below, signed; to send "
                 f"other words, say \"nudge {lane['label']}: <your words>\".")
    return _out(text, project, [p] if p else [], lane["key"])


def idle_lines(v: dict[str, Any]) -> list[str]:
    """One sentence per idle session with open to-dos, saying how to wake it: words only, nothing proposed (the
    Swarm's idle lines say the same: kernel/swarm_idle.py)."""
    from kernel import swarm_idle

    return [swarm_idle.sentence(r) for r in swarm_idle.lanes(v)][:MAX_IDLE]


def _idle(factory: Any, project: Any, persona: str, v: dict[str, Any], coding: list[dict[str, Any]],
          rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    idle = [r for r in coding if not r.get("active")]
    if not idle:
        return _out(f"{v['said']}\nNo session is idle: every session seen in this window is active now.", project, [])
    lines = [v["said"]] + [f"- {r['label']}: {last_did(r, rows.get(r['key']), v['now'])}" for r in idle[:6]]
    props = [p for r in idle if r.get("todos_open") for p in [_nudge(factory, project, persona, r,
                                                                     rows.get(r["key"]) or {})] if p][:MAX_IDLE]
    if props:
        lines.append("A nudge to carry on is proposed for each idle session with open to-dos: confirm it below, "
                     "signed; to send other words, say \"nudge <its label>: <your words>\".")
    return _out("\n".join(lines), project, props)


def answer(factory: Any, project: Any, persona: str, question: str) -> dict[str, Any] | None:
    """A question about one named session, or about the idle ones; else None."""
    q = question or ""
    m = SESSION.search(q)
    if project is None or not (IDLE.search(q) or (m and ASKED.search(q) and not STARTING.search(q))):
        return None
    from kernel import swarm

    v = swarm.view(project, "7d")
    coding = [r for r in v["lanes"] if r.get("band") == "coding" and r.get("session")]
    rows = _rows(project)
    if IDLE.search(q):
        return _idle(factory, project, persona, v, coding, rows)
    if m is None:   # not idle: the question named a session (the test above)
        return None
    picked = _pick(coding, m)
    return _one(factory, project, persona, v, picked[0], rows) if picked else _none(project, v, m)


def _none(project: Any, v: dict[str, Any], m: re.Match[str]) -> dict[str, Any]:
    """No session of that id or tool in the window, the tool named as the Swarm labels it ("No Cursor session")."""
    from kernel.agent_sessions import HARNESS_WORDS

    sid, tool = m.group("sid") or m.group("sid2"), _tool(m)
    who = f"session {sid}" if sid else f"{HARNESS_WORDS.get(tool, tool or 'coding agent')} session"
    return _out(f"{v['said']}\nNo {who} worked on {project.meta.get('title') or project.pid} in the last 7 days. The "
                "Swarm lists the sessions it sees.", project, [])


__all__ = ["SESSION", "answer", "idle_lines", "last_did", "prefill"]
