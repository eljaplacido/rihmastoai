"""Resume a coding-agent session headless, from the Swarm (FR-SWM2-AC-13): governed like any console run.

A session that has ended in its window can carry on without one: its tool resumes it by id with one instruction.

    claude-code: claude --resume <id> -p <text>
    codex:       codex exec resume <id> <text>
    opencode:    opencode run --session <id> <text>

The Antigravity CLI and Cursor have no headless resume Rihmasto knows: they are opened in their own window.

``offer(row)`` says whether it can be done here, and the exact command: the tool must be on this computer (on PATH)
and the session's folder too. ``resume`` refuses a session running now ("nudge it instead") and one a person paused
(kernel/agent_hold.py: resume it first), then runs the command through the governed console (kernel/console.py):
the console's personas, its time limit, a job with its log under ``<home>/jobs/`` (the Console view follows it
live) and ``console_ran`` on the ledger, in the session's own folder. ``agent_resumed`` names the lane, the tool,
the job, the person and the persona, never the text.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from kernel.canon import DecisionRefused

COMMANDS = {"claude-code": ("claude", ["--resume", "{id}", "-p", "{text}"]),
            "codex": ("codex", ["exec", "resume", "{id}", "{text}"]),
            "opencode": ("opencode", ["run", "--session", "{id}", "{text}"])}
NO_HEADLESS = {"agy": "no headless resume is known for the Antigravity CLI: open it in its window",
               "cursor": "no headless resume is known for Cursor: open the conversation in its window"}
MAX_TEXT = 2000
TIMEOUT = 1800
FIND = shutil.which        # how a tool is found on this computer's PATH


def argv(harness: str, sid: str, text: str) -> list[str]:
    exe, args = COMMANDS[harness]
    return [exe, *(a.replace("{id}", sid).replace("{text}", text) for a in args)]


def offer(row: dict[str, Any], which: Any = None) -> dict[str, Any]:
    """Whether the session can be resumed headless here, and the command a person sees before confirming."""
    which = which or FIND
    harness = str(row.get("harness") or "")
    if harness in NO_HEADLESS or harness not in COMMANDS:
        return {"can": False, "why_not": NO_HEADLESS.get(harness, f"{harness} has no headless resume")}
    exe = COMMANDS[harness][0]
    folder = row.get("folder_path")
    preview = " ".join(argv(harness, str(row.get("id") or ""), "<what you tell it>"))
    if not which(exe):
        return {"can": False, "why_not": f"{exe} is not on this computer's PATH", "command": preview}
    if not folder or not Path(str(folder)).is_dir():
        return {"can": False, "why_not": "the session's folder is not on this computer", "command": preview}
    if row.get("active"):
        return {"can": False, "why_not": "it is running in its window: nudge it instead", "command": preview}
    return {"can": True, "command": preview, "folder": str(folder)}


def _row(project: Any, lane: str) -> dict[str, Any]:
    from kernel import agent_sessions

    found = agent_sessions.sessions(project, fresh=True)
    row = next((s for s in found["sessions"] if s["lane"] == lane), None)
    if row is None:
        raise KeyError(f"no session {lane} on this project")
    return row


def resume(project: Any, lane: str, text: str, *, person: str, persona: str, jobs: Any = None,
           which: Any = None, on_end: Any = None) -> dict[str, Any]:
    """Run the tool's resume command in the session's folder through the console, signed; the job and what it said."""
    from kernel import access_isolation as kisolation
    from kernel import agent_hold, console
    from kernel import console_run as crun

    text = " ".join(str(text or "").split())
    if not text or len(text) > MAX_TEXT:
        raise ValueError(f"say what the agent should do next, in at most {MAX_TEXT} characters")
    row = _row(project, lane)
    if agent_hold.held(project.path("."), str(row["id"])):
        raise DecisionRefused("it is paused from Rihmasto: resume it first (Resume), then resume it headless")
    got = offer(row, which)
    if not got["can"]:
        raise DecisionRefused(got["why_not"])
    console.check_persona(project, person, persona)
    kisolation.runner(kisolation.SUITE)
    full = argv(row["harness"], str(row["id"]), text)
    plan = crun.isolate(crun.Plan(argv=full, cwd=Path(got["folder"]), env=console._env(project),
                                  display=f"{got['command'].rsplit(' ', 1)[0]} <your instruction>"[:400],
                                  workspace="session_folder"))
    path = console.log_path(project)

    def ended(out: dict[str, Any]) -> None:
        def write() -> None:
            console.record(project, plan, out, person=person, persona=persona, log=path, via="swarm resume")
        (on_end or (lambda w: w()))(write)

    job = (jobs or crun.JOBS).start(plan, path, timeout=TIMEOUT, on_end=ended)
    project.log("agent_resumed", {"lane": lane, "harness": row["harness"], "job": job, "person": person.strip(),
                                  "persona": persona})
    return {"job": job, "lane": lane, "log": path.name, "command": plan.display,
            "said": f"{row.get('harness_label') or row['harness']} {str(row['id'])[:8]} resumes headless in "
                    f"{got['folder']}: follow it on Console (job {job})."}


__all__ = ["COMMANDS", "NO_HEADLESS", "argv", "offer", "resume"]
