"""Pause and resume one coding-agent session from Rihmasto (FR-SWM2-AC-10).

A person pauses a Claude Code session: ``hold`` writes ``<project>/agent_holds/<the session's first 8>.json`` (who,
as which persona, when, why), the folder Rihmasto's live hook reads on every step (kernel/agent_hook_fast.py, with
``os.path`` only). While it is there the hook answers the session's next tool call, tool result or prompt with
``{"continue": false, "stopReason": "Paused from Rihmasto by <who>: <why>..."}`` (before a tool call also a
``deny``), so the session stops at its next step; at its stop the hook never holds it again, so there is no loop.

Only Claude Code has a hook that can stop it. Cursor, Codex, OpenCode and the Antigravity CLI get a clear refusal:
nudge them, or stop them in their own window.

``release`` takes the hold away and says how the session goes on: one still open in its window is told
"Resumed: carry on" with a nudge delivered at its next prompt (type 'continue' there); a session that ended is
resumed headless (kernel/session_resume.py) or by its own command. Both are a named person's with a persona, signed
and ledgered (``agent_held``, ``agent_released``); a reason's text stays in the hold file, never in the ledger.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

HOLDS = "agent_holds"
HOLDERS = ("developer", "it", "operations")
PAUSABLE = ("claude-code",)
WORDS = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
         "agy": "The Antigravity CLI"}


def short(session: str) -> str:
    return "".join(c for c in str(session or "") if c.isalnum() or c == "-")[:8].lower()


def hold_path(project_dir: str | Path, session: str) -> Path:
    return Path(project_dir) / HOLDS / f"{short(session) or 'unknown'}.json"


def held(project_dir: str | Path, session: str) -> dict[str, Any] | None:
    """The hold on a session, or None: cheap, as the fast hook does it (an exists test, then the small file)."""
    path = os.path.join(str(project_dir), HOLDS, (short(session) or "unknown") + ".json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return {"by": "someone", "reason": ""}
    return doc if isinstance(doc, dict) else {"by": "someone", "reason": ""}


def _lane(lane: str) -> tuple[str, str]:
    harness, _, sid = str(lane or "").partition(":")
    if not harness or not short(sid):
        raise ValueError("name the session's lane, such as claude-code:1a2b3c4d")
    return harness, short(sid)


def _signer(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a named person pauses or resumes a session")
    if persona not in HOLDERS:
        raise DecisionRefused(f"as {persona} you may not pause or resume a coding agent (may: {', '.join(HOLDERS)})")


def why_not(harness: str) -> str | None:
    """Why a session of this tool cannot be paused from Rihmasto, or None when it can."""
    if harness in PAUSABLE:
        return None
    return (f"{WORDS.get(harness, harness)} has no hook Rihmasto can stop it with: nudge it or stop it in its "
            "window")


def hold(project: Any, lane: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Pause the session at its next step, signed by ``person``; refused for a tool with no stopping hook."""
    _signer(person, persona)
    harness, sid = _lane(lane)
    refused = why_not(harness)
    if refused:
        raise DecisionRefused(refused)
    doc = {"lane": f"{harness}:{sid}", "harness": harness, "by": person.strip(), "persona": persona,
           "at": project.factory.clock.stamp(), "reason": " ".join(str(reason or "").split())[:200]}
    path = hold_path(project.path("."), sid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, path)
    project.log("agent_held", {"lane": doc["lane"], "person": doc["by"], "persona": persona})
    return doc | {"said": f"{WORDS[harness]} {sid} is paused: it stops at its next tool call or prompt, and stays "
                          "stopped until you resume it."}


def release(project: Any, lane: str, *, person: str, persona: str, active: bool | None = None) -> dict[str, Any]:
    """Take the hold away; says how the session carries on (and nudges an open one to)."""
    _signer(person, persona)
    harness, sid = _lane(lane)
    path = hold_path(project.path("."), sid)
    if not path.is_file():
        raise DecisionRefused(f"{harness}:{sid} is not paused")
    path.unlink()
    project.log("agent_released", {"lane": f"{harness}:{sid}", "person": person.strip(), "persona": persona})
    out: dict[str, Any] = {"lane": f"{harness}:{sid}", "released": True}
    if active is False:
        return out | {"how": "resume_headless",
                      "said": f"Resumed. The session has ended: resume it headless from the Swarm, or run its own "
                              f"resume command (claude --resume {sid}...) in its folder."}
    from kernel import nudge

    try:
        n = nudge.create(project, to=harness, session=sid, kind="instruct", text="Resumed: carry on",
                         person=person, persona=persona)
    except nudge.NudgeRefused:
        n = None
    return out | {"how": "continue", "nudge": n["id"] if n else None,
                  "said": "Resumed. Type 'continue' in its window: it carries on, and reads 'Resumed: carry on' at "
                          "its next prompt."}


def listed(project: Any) -> dict[str, dict[str, Any]]:
    """Every hold on the project, by lane."""
    folder = project.path(HOLDS)
    out: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return out
    for f in folder.glob("*.json"):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("lane"):
            out[str(doc["lane"])] = doc
    return out


def of_session(project: Any, harness: str, session: str) -> dict[str, Any] | None:
    """The hold on one session as the Swarm shows it ('paused by X since T'), or None."""
    if harness not in PAUSABLE or not session:
        return None
    got = held(project.path("."), session)
    if not got:
        return None
    since = str(got.get("at") or "")[:16].replace("T", " ")
    return got | {"said": f"paused by {got.get('by') or 'someone'} since {since}"}


__all__ = ["HOLDERS", "HOLDS", "PAUSABLE", "held", "hold", "hold_path", "listed", "of_session", "release", "why_not"]
