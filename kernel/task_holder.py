"""Who holds each task now (FR-LND1-AC-10): a person, a coding agent session, a hand-off waiting, or Rihma's builder.

The Tasks view said a task's status, a person's mark and the agents that ever touched it, never who has it now, and a
task never led to the Swarm lane of the session working on it. By rule, from the records, the newest act winning:

- **Rihma's builder**: the factory's builder cell is building it now (its gate status ``building``);
- **a coding agent session**: a session recorded by the session hooks (kernel/devsessions.py) that names the task and
  has not ended, or a live session (kernel/agent_sessions.py) whose branch, title, last prompt or to-do list names it;
  its lane is the session's Swarm lane (``claude-code:1a2b3c4d``);
- **a hand-off**: the task handed to an agent (kernel/handoff_state.py) and not answered yet; sent into a session, its
  lane is that session's;
- **a person**: ``task_started`` by a person and not marked done.

Each holder says since when, why (the evidence), its lane's link (``#/p/<pid>/swarm/<lane>``) when it has one, and
``stale`` when its session ended or its hand-off stalled (kernel/swarm_tracker.py ``HANDOFF_STALL_H``). A task merged
or marked done has none. ``by_lane`` turns it round: the tasks each Swarm lane holds. Reading only.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel.agent_sessions import lane_id
from kernel.graph_records import object_of as _d
from kernel.swarm_tracker import moment as _at  # a stamp read as an aware time, or None

TOOLS = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
         "agy": "Antigravity CLI", "generic": "any coding agent", "coding-agent": "any coding agent"}
BUILDER = {"kind": "rihma", "name": "Rihma's builder", "lane": "rihma:builder", "label": "Rihma's builder"}
TASK_WORD = re.compile(r"\bT-\d{1,6}\b", re.I)


def _href(pid: str, lane: str | None) -> str | None:
    return f"#/p/{pid}/swarm/{lane}" if lane else None


def _named(text: Any) -> set[str]:
    return {m.upper() for m in TASK_WORD.findall(str(text or ""))}


# -- the candidates -------------------------------------------------------------------------------------------

def _builder(states: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The tasks the factory's builder cell is building now (its gate status), since its round began when kept."""
    out = {}
    for tid, st in states.items():
        if _d(st).get("status") == "building":
            rounds = _d(st).get("rounds") or []
            since = _d(rounds[-1]).get("at") if rounds and isinstance(rounds[-1], dict) else _d(st).get("updated_at")
            out[tid] = BUILDER | {"since": since, "why": "the factory's builder cell is building it now",
                                  "stale": False}
    return out


def _recorded(project: Any) -> list[dict[str, Any]]:
    """The sessions the session hooks recorded that name tasks: one holder candidate per task, open or ended."""
    from kernel import devsessions

    last: dict[str, dict[str, Any]] = {}
    for s in devsessions.sessions(project):
        last[f"{s.get('harness')}|{s.get('session')}"] = s
    opened = {f"{s.get('harness')}|{s.get('session')}" for s in devsessions.open_sessions(project)}
    out = []
    for key, s in last.items():
        tasks = {str(t).upper() for t in (s.get("tasks") or [])} | _named(s.get("branch"))
        if not tasks:
            continue
        harness, sid = str(s.get("harness") or ""), str(s.get("session") or "")
        out.append({"tasks": tasks, "kind": "agent", "harness": harness, "session": sid[:8],
                    "lane": lane_id(harness, sid), "since": s.get("resumed") or s.get("at"),
                    "label": f"{TOOLS.get(harness, harness)} {sid[:8]}", "stale": key not in opened,
                    "why": "its session recorded the task" + ("" if key in opened else " and has ended")})
    return out


def _live(project: Any, sessions: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The coding agents' own sessions whose branch, title, last prompt or to-do list names a task."""
    if sessions is None:
        try:
            from kernel import agent_sessions

            sessions = agent_sessions.sessions(project)["sessions"]
        except (OSError, ValueError, RuntimeError, KeyError):
            sessions = []
    out = []
    for s in sessions:
        todos = " ".join(str(_d(t).get("content") or "") for t in s.get("todos") or [])
        tasks = _named(s.get("branch")) | _named(s.get("title")) | _named(s.get("last_prompt")) | _named(todos)
        if not tasks:
            continue
        harness, sid = str(s.get("harness") or ""), str(s.get("id") or "")
        label = f"{s.get('harness_label') or TOOLS.get(harness, harness)} {sid[:8]}"
        out.append({"tasks": tasks, "kind": "agent", "harness": harness, "session": sid[:8],
                    "lane": s.get("lane") or lane_id(harness, sid), "since": s.get("started_at")
                    or s.get("last_active_at"), "act": s.get("last_active_at"), "label": label,
                    "stale": not s.get("active"),
                    "why": "its session names the task" + ("" if s.get("active") else "; it is not active now")})
    return out


def _session_of(project: Any) -> dict[str, str]:
    """The session a hand-off was sent into (kernel/handoff_live.py), by its message."""
    out = {}
    for rec in project.ledger().of_kind("agent_handoff"):
        pl = _d(_d(rec.get("event")).get("payload"))
        if pl.get("via") == "session" and pl.get("session"):
            out[str(pl.get("message"))] = str(pl["session"])
    return out


def _handed(project: Any, now: dt.datetime) -> list[dict[str, Any]]:
    from kernel import handoff_find
    from kernel.swarm_tracker import HANDOFF_STALL_H

    into = _session_of(project)
    out = []
    for h in handoff_find._states(project):
        if not h.get("task") or h.get("current") in ("answered", "done"):
            continue
        sess = into.get(str(h.get("handoff")))
        lane = lane_id(str(h["to"]), sess) if sess else None
        at = _at(h.get("at"))
        late = bool(at and h.get("current") == "copied" and (now - at).total_seconds() >= HANDOFF_STALL_H * 3600)
        out.append({"tasks": {str(h["task"]).upper()}, "kind": "agent", "to": h["to"], "via": "handoff",
                    "handoff": h["handoff"], "lane": lane, "since": h.get("at"), "session": sess,
                    "label": f"{TOOLS.get(h['to'], h['to'])} (hand-off {h['handoff']})",
                    "stale": bool(h.get("stale")) or late,
                    "why": f"handed to it {str(h.get('via_word') or '').lower()}; {h.get('said') or ''}".strip()})
    return out


def _people(marks: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for tid, m in marks.items():
        st = _d(m.get("started"))
        if st and not m.get("done"):
            out.append({"tasks": {str(tid).upper()}, "kind": "person", "name": st.get("person"),
                        "persona": st.get("persona"), "since": st.get("at"), "lane": None, "stale": False,
                        "label": str(st.get("person") or "a person"), "why": "started by a person, not marked done"})
    return out


# -- the holders ----------------------------------------------------------------------------------------------

def _newest(found: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The newest act wins; a live holder over a stale one when both are as new."""
    epoch = dt.datetime.min.replace(tzinfo=dt.UTC)
    return max(found, key=lambda c: (_at(c.get("act") or c.get("since")) or epoch, not c.get("stale")), default=None)


def holders(project: Any, *, sessions: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any] | None]:
    """Every task of the project's contract with its holder now, or None."""
    from kernel import task_detail

    contract = task_detail._contract(project)
    tids = [str(t["id"]) for t in contract.get("tasks") or [] if isinstance(t, dict) and t.get("id")]
    states, marks = task_detail._states(project), task_detail._marks(project)
    now = project.factory.clock.now()
    builder = _builder(states)
    pool = _recorded(project) + _live(project, sessions) + _handed(project, now) + _people(marks)
    out: dict[str, dict[str, Any] | None] = {}
    for tid in tids:
        status = task_detail.effective(str(_d(states.get(tid)).get("status") or "pending"), marks.get(tid, {}))
        if status in ("merged", "done"):
            out[tid] = None
            continue
        if tid in builder:
            out[tid] = builder[tid] | {"href": _href(project.pid, BUILDER["lane"])}
            continue
        best = _newest([c for c in pool if tid.upper() in c["tasks"]])
        out[tid] = None if best is None else {k: v for k, v in best.items() if k not in ("tasks", "act")} | {
            "href": _href(project.pid, best.get("lane"))}
    return out


def holder_of(project: Any, tid: str, *, sessions: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    return holders(project, sessions=sessions).get(str(tid or "").strip())


def by_lane(project: Any, *, sessions: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
    """The tasks each Swarm lane holds now: the reverse of ``holders``."""
    out: dict[str, list[str]] = {}
    for tid, h in holders(project, sessions=sessions).items():
        if h and h.get("lane"):
            out.setdefault(str(h["lane"]), []).append(tid)
    return out


def said(tid: str, h: dict[str, Any] | None) -> str:
    """The holder in one sentence, as the Tasks view and Ask Rihma say it."""
    if h is None:
        return f"Nobody holds {tid} now."
    when = f" since {str(h['since'])[:16].replace('T', ' ')}" if h.get("since") else ""
    stale = " It looks stalled: " + ("its session ended." if h.get("session") and h.get("kind") == "agent"
                                     and h.get("via") != "handoff" else "nothing came back from it.") \
        if h.get("stale") else ""
    return f"{tid} is held by {h['label']}{when} ({h['why']}).{stale}"


__all__ = ["BUILDER", "by_lane", "holder_of", "holders", "said"]
