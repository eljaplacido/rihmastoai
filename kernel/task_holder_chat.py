"""Ask Rihma who holds a task, and what an agent is working on here (FR-LND1-AC-10), by rule from kernel/task_holder.py.

- "who holds T-003?", "who is working on T-003?", "who has T-003?": its holder now (a person, a coding agent session,
  a hand-off waiting, or Rihma's builder), since when and why, and the next step: open its Swarm lane, nudge it when
  it looks stalled (``nudge_agent`` proposed, signed when confirmed), or start the task when nobody holds it
  (``start_task`` proposed);
- "what is Claude Code working on here?": the tasks each of that tool's sessions holds now, each with its lane.

Reading only until a person confirms a proposal. Take me there opens the task (control ``task_holder``).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import task_holder

HOLDS = re.compile(r"\bwho(?:'s| is)?\s+(?:holds?|has|owns|(?:is\s+)?(?:working|on)(?:\s+on)?|doing)\s+"
                   r"(?P<task>T-\d{1,6})\b", re.I)
_TOOL = r"claude(?:[ -]?code)?|cursor|codex|open ?code"
WORKING = re.compile(
    r"\bwhat\s+(?:is|are)\s+(?P<tool>" + _TOOL + r")\s+(?:working on|doing|holding)\b|"
    r"\b(?:what|which)\s+tasks?\s+(?:is|are)\s+(?P<tool2>" + _TOOL + r"|(?:the |my )?(?:coding )?agents?)\s+"
    r"(?:working on|doing|holding)\b|"
    r"\bwhat\s+(?:is|are)\s+(?P<tool3>(?:the |my )?(?:coding )?agents?)\s+holding\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def _out(text: str, project: Any, route: str, propose: list | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "task_holder"}, "propose": propose or [],
            "dropped": [], "sources": ["the tasks", "the agent swarm"], "by": "rule", "matches": ["task_holder"]}


def _next(factory: Any, project: Any, persona: str, tid: str, h: dict[str, Any] | None) -> tuple[str, list]:
    from kernel import assistant_ops

    if h is None:
        p = assistant_ops.proposal(factory, "start_task", {"project": project.pid, "item": tid}, persona=persona,
                                   project=project, summary=f"Start {tid}")
        return "Next: start it yourself (Start it on the task), or hand it to a coding agent.", [p] if p else []
    if h.get("stale") and h.get("kind") == "agent":
        to = h.get("harness") or h.get("to") or "claude-code"
        args = {"project": project.pid, "to": to if to != "generic" else "coding-agent", "kind": "ask",
                "text": f"Where does {tid} stand? Report back in the agent channel."}
        if h.get("session"):
            args["session"] = h["session"]
        p = assistant_ops.proposal(factory, "nudge_agent", args, persona=persona, project=project,
                                   summary=f"Nudge {h['label']} about {tid}")
        return "Next: nudge it (confirm below), or open its lane on the Swarm.", [p] if p else []
    if h.get("href"):
        return "Next: open its lane on the Swarm to see what it is doing now.", []
    return "Next: open the task to see its history.", []


def _holds(factory: Any, project: Any, persona: str, tid: str) -> dict[str, Any]:
    h = task_holder.holder_of(project, tid)
    if tid not in task_holder.holders(project):
        return _out(f"{project.meta.get('title') or project.pid} has no task {tid}.", project,
                    f"#/p/{project.pid}/tasks")
    nxt, props = _next(factory, project, persona, tid, h)
    route = str(h["href"]) if h and h.get("href") and not h.get("stale") else f"#/p/{project.pid}/tasks/{tid}"
    return _out(f"{task_holder.said(tid, h)} {nxt}", project, route, props)


def _tool(word: str) -> str | None:
    low = word.lower()
    return next((v for k, v in TOOLS.items() if low.startswith(k)), None)


def _working(project: Any, word: str) -> dict[str, Any]:
    tool = _tool(word)
    held = task_holder.holders(project)
    mine = [(tid, h) for tid, h in held.items() if h and h.get("kind") == "agent"
            and (tool is None or tool in (h.get("harness"), h.get("to")))]
    name = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode"}.get(
        tool or "", "the coding agents")
    if not mine:
        return _out(f"No task of this project is held by {name} now: no session of it names a task, and nothing was "
                    "handed to it that is still open. Hand it a task from the Tasks view, or nudge it on the Swarm.",
                    project, f"#/p/{project.pid}/tasks")
    lines = [f"- {tid}: {h['label']}" + (f", lane {h['lane']}" if h.get("lane") else "")
             + (" (looks stalled)" if h.get("stale") else "") for tid, h in mine[:8]]
    first = next((h["href"] for _, h in mine if h.get("href")), f"#/p/{project.pid}/swarm")
    return _out(f"{name} holds {len(mine)} task{'s' if len(mine) != 1 else ''} here now:\n" + "\n".join(lines)
                + "\nTake me there opens its lane on the Swarm.", project, first)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    if project is None or project.pid.startswith("_"):
        return None
    q = " ".join(str(question or "").split())
    m = HOLDS.search(q)
    if m:
        return _holds(factory, project, persona, m.group("task").upper())
    w = WORKING.search(q)
    if w and re.search(r"\b(here|on this|this project|tasks?|holding)\b", q, re.I):
        return _working(project, w.group("tool") or w.group("tool2") or w.group("tool3"))
    return None


__all__ = ["answer"]
