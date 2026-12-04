"""Hand off into a chosen running session (FR-SWM2-AC-5, FR-BRG1): the brief goes into the session, not a clipboard.

Copy, Download and Run live in Console (kernel/agent_bridge.py, cockpit/bridge_routes.py) never reach a session that
already works on the project: a copied brief waits until someone pastes it. Here a person picks one running session of
a coding agent (Claude Code 1a2b3c4d) and Rihmasto delivers the whole brief into it:

- ``deliver``: the brief (a change's, a task's, or the project's) is rendered, stored beside the project's records
  (``handoff_briefs/<message>.md``), recorded as a hand-off ``via`` ``session`` (``agent_handoff`` in the ledger, a
  ``handoff`` post in the channel naming the task or change), and a ``handoff`` nudge (kernel/nudge.py) is sent to
  exactly that session: its hook (kernel/agent_hook.py) claims it at the session's next prompt, tool call or stop,
  and ``brief_text`` puts the whole brief into the session with it. Another session of the same tool is never given
  it. The same brief to the same session within ``AGAIN_MIN`` minutes is refused, naming the first;
- ``brief_text``: the stored brief for a ``handoff`` nudge, empty for every other nudge.

The tracker (kernel/swarm_tracker.py) then shows it handed, picked up once the nudge is delivered, answered when the
agent reports back. Every write is a named person's, signed.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel import agent_bridge as bridge
from kernel import agent_channel as ch
from kernel import nudge
from kernel.task_detail import TaskRefused  # a refusal with its HTTP status

AGAIN_MIN = 10
BRIEFS = "handoff_briefs"
MAX_NUDGE = 300
TASK = re.compile(r"T-\d{1,6}\Z", re.I)
SESSION = re.compile(r"[0-9a-z-]{6,64}\Z")


class HandoffRefused(TaskRefused):
    """A hand-off into a session that is not taken, with the HTTP status it answers with."""


def _brief(project: Any, change: str | None) -> dict[str, Any]:
    """A task's brief narrowed to it (kernel/task_detail.py), else the change's or the project's."""
    if change and TASK.match(change):
        from kernel import task_detail

        try:
            return task_detail.brief(project, change.upper())
        except task_detail.TaskRefused as exc:
            raise HandoffRefused(str(exc), exc.status) from None
    try:
        return bridge.brief(project, change=change or None)
    except (KeyError, ValueError) as exc:
        raise HandoffRefused(str(exc.args[0] if exc.args else exc)) from None


def _not_again(project: Any, to: str, session: str, sha: str) -> None:
    """The same brief into the same session minutes ago is one hand-off, not two (as cockpit/bridge_routes.py)."""
    now = dt.datetime.fromisoformat(project.factory.clock.stamp().replace("Z", "+00:00"))
    for rec in reversed(project.ledger().of_kind("agent_handoff")):
        ev = rec.get("event") or {}
        pl = ev.get("payload") or {}
        try:
            at = dt.datetime.fromisoformat(str(ev.get("at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if (now - at).total_seconds() > AGAIN_MIN * 60:
            return
        if (pl.get("to"), pl.get("via"), pl.get("session"), pl.get("sha256")) == (to, "session", session, sha):
            raise HandoffRefused(f"Already handed: {pl.get('message')} at {str(ev.get('at'))[11:16]}, the same brief "
                                 f"into the same session. The Swarm shows whether it was picked up.", 409)


def _record(project: Any, b: dict[str, Any], *, to: str, session: str, person: str, persona: str, text: str,
            task: str | None) -> dict[str, Any]:
    """The hand-off in the channel and the ledger, as agent_bridge.record does it, sent into one session."""
    change = b["change"]["id"] if b.get("change") else None
    task = task or (change if (b.get("change") or {}).get("kind") == "task" else None)
    named = task or change
    words = f"Handed off to {bridge.AGENTS.get(to, to)} (sent into session {session})" + \
        (f", for {named}" if named else "") + "."
    msg = ch.post(project, author=ch.person(person, persona), kind="handoff", text=words,
                  refs={"cards": [change] if change and change != task else [], "tasks": [task] if task else [],
                        "criteria": [c["id"] for c in b["criteria"]][:20]})
    project.log("agent_handoff", {"to": to, "via": "session", "session": session, "person": person,
                                  "persona": persona, "change": change, "task": task,
                                  "sha256": bridge.digest(text), "message": msg["id"]})
    return msg | {"task": task, "change": change}


def _nudge_words(msg: dict[str, Any], b: dict[str, Any]) -> str:
    named = msg.get("task") or msg.get("change")
    said = f"Pick up hand-off {msg['id']}" + (f" for {named}" if named else "") + f": {b.get('goal') or ''}"
    said = " ".join(said.split())
    return said if len(said) <= MAX_NUDGE else said[:MAX_NUDGE - 3].rsplit(" ", 1)[0] + "..."


def _checked(to: str, session: str, person: str, persona: str) -> tuple[str, str]:
    """The tool and the session's first 8 characters, checked, and the person who signs it."""
    tool = str(to or "").strip().lower()
    if tool not in nudge.TARGETS or tool == nudge.ANY:
        raise HandoffRefused(f"to is one session's tool: {', '.join(t for t in nudge.TARGETS if t != nudge.ANY)}")
    sess = str(session or "").strip().lower()
    if not SESSION.match(sess):
        raise HandoffRefused("name the session by at least the first 6 characters of its id")
    try:
        nudge._signs(person, persona)
    except nudge.NudgeRefused as exc:
        raise HandoffRefused(str(exc), 403) from None
    return tool, sess[:8]


def deliver(project: Any, *, to: str, session: str, change: str | None, person: str,
            persona: str) -> dict[str, Any]:
    """Send a hand-off's whole brief into one running session of a coding agent; signed by a named person."""
    to, sess = _checked(to, session, person, persona)
    named = (change or "").strip() or None
    b = _brief(project, named)
    text = bridge.render(b)
    _not_again(project, to, sess, bridge.digest(text))
    msg = _record(project, b, to=to, session=sess, person=person, persona=persona, text=text,
                  task=named.upper() if named and TASK.match(named) else None)
    path = project.path(BRIEFS, f"{msg['id']}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    refs: dict[str, Any] = {"handoff": msg["id"]}
    if msg.get("task"):
        refs["tasks"] = [msg["task"]]
    elif msg.get("change"):
        refs["cards"] = [msg["change"]]
    made = nudge.create(project, to=to, session=sess, kind="handoff", text=_nudge_words(msg, b), person=person,
                        persona=persona, refs=refs)
    return {"message": {k: msg[k] for k in ("id", "at", "text")}, "nudge": made, "task": msg.get("task"),
            "change": msg.get("change")}


def sessions(project: Any, to: str | None = None) -> list[dict[str, Any]]:
    """The sessions a hand-off can go into (of one tool, or every tool), active first, each with its reach."""
    from kernel import swarm

    rows = [s for s in swarm.lanes_listed(project) if not to or s.get("harness") == to]
    rows.sort(key=lambda s: str(s.get("last_active_at") or ""), reverse=True)
    rows.sort(key=lambda s: not s.get("active"))          # the active ones first, the newest first within each
    out = []
    for s in rows:
        reach = swarm.reach_for(project, str(s.get("harness") or ""), str(s.get("id") or "")[:8])
        out.append({**{k: s.get(k) for k in ("lane", "id", "harness", "harness_label", "title", "folder", "active",
                                              "last_active_at", "branch")},
                    "short": str(s.get("id") or "")[:8], "reach": {k: reach.get(k) for k in ("level", "word", "tone",
                                                                                           "said", "fix")}})
    return out


def target(project: Any, to: str, session: str) -> dict[str, Any]:
    """The session named, with its reach; refused when no such session is seen (404) or it cannot be reached (409)."""
    short = str(session or "").strip().lower()[:8]
    hit = next((s for s in sessions(project, to) if s["short"] == short), None)
    if hit is None:
        raise HandoffRefused(f"no {nudge.TARGETS.get(to, to)} session {short} is seen on this project: choose one of "
                             "its sessions on the Swarm", 404)
    reach = hit["reach"]
    if reach.get("level") == "unreachable":
        fix = (reach.get("fix") or {}).get("said") or "connect it on the Swarm first"
        raise HandoffRefused(f"{nudge.TARGETS.get(to, to)} session {short} cannot be reached: {reach.get('said')} "
                             f"First: {fix}.", 409)
    return hit


def brief_text(project: Any, n: dict[str, Any]) -> str:
    """The whole brief a ``handoff`` nudge carries into its session, or empty for any other nudge."""
    mid = str((n.get("refs") or {}).get("handoff") or "")
    if n.get("kind") != "handoff" or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", mid):
        return ""
    try:
        body = project.path(BRIEFS, f"{mid}.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    return f"\n\nThe brief of hand-off {mid} follows. Work from it, then report back as it says.\n\n{body}"


__all__ = ["AGAIN_MIN", "HandoffRefused", "brief_text", "deliver", "sessions", "target"]
