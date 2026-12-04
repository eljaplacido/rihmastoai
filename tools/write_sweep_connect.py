"""The write sweep's resolvers for the swarm's controls and held decisions (tools/write_sweep.py, FR-SWP1; FR-SWM2,
FR-QRM1): pause and let a coding agent session carry on, re-run a pipeline record, endorse a card from a viewpoint and
set a project's quorum. Each reads the record its operation acts on the way its own view reads it, and returns the
project and the arguments; with none it raises NotPressed("nothing").

Resuming a session headless runs the agent's own program on this machine: never pressed here (write_sweep_args.py
NOT_HERE, "machine").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, _projects

Found = tuple[Any, dict[str, Any]]


def _session(f: Any, paused: bool) -> Found:
    """A Claude Code session a project's swarm sees (paused or not, as asked)."""
    from kernel import agent_hold, agent_sessions

    for p in _projects(f):
        for s in agent_sessions.sessions(p)["sessions"]:
            if s["harness"] in agent_hold.PAUSABLE and bool(agent_hold.held(p.path("."), str(s["id"]))) == paused:
                return p, {"lane": s["lane"], "project": p.pid, **({} if paused else {"reason": "the write sweep"})}
    raise NotPressed("nothing", "a paused coding agent session" if paused else "a coding agent session")


def session_to_pause(f: Any) -> Found:
    return _session(f, False)


def session_paused(f: Any) -> Found:
    return _session(f, True)


def record_to_rerun(f: Any) -> Found:
    """The newest automation's run or check's run on a project's swarm that can run again here."""
    from kernel import run_events, swarm_rerun

    for p in _projects(f):
        for ev in reversed(run_events.events(p, kinds=("automation_ran", "check_ran"))):
            got = swarm_rerun.offer(ev)
            if got.get("lane") and not got.get("why_not"):
                return p, {"lane": got["lane"], "mark": str(ev["id"]), "project": p.pid}
    raise NotPressed("nothing", "an automation's or a check's run on a project")


def card_to_endorse(f: Any) -> Found:
    """An open change card, endorsed from the customer's viewpoint."""
    from kernel.canon import Canon

    for p in _projects(f):
        c = next(iter(Canon(p).cards(state="open", kind="change")), None)
        if c is not None:
            return p, {"card": c["id"], "lens": "customer", "verdict": "approve", "project": p.pid}
    raise NotPressed("nothing", "an open change card")


def quorum_as_it_is(f: Any) -> Found:
    """A project's quorum set again to what it is (nothing it decides is held by the sweep)."""
    from kernel import quorum

    p = next(iter(_projects(f)), None)
    if p is None:
        raise NotPressed("nothing", "a project")
    pol = quorum.policy(p)
    return p, {"required_approvals": pol["required_approvals"], "no_self_approval": pol["no_self_approval"],
               "require_touched_lenses": pol["require_touched_lenses"], "project": p.pid}


CONNECT: dict[str, Callable[[Any], Found]] = {
    "hold_session": session_to_pause, "resume_session": session_paused, "rerun_lane": record_to_rerun,
    "endorse_card": card_to_endorse, "set_quorum": quorum_as_it_is,
}

__all__ = ["CONNECT"]
