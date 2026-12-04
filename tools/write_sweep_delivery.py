"""The write sweep's resolvers for work and asks delivered to agents where they are (tools/write_sweep.py, FR-SWP1;
FR-XAG2, FR-RMN1, FR-SWM2-AC-5/6). Each reads the record its operation acts on the way its own view reads it, and
returns the project and the arguments; with none it raises NotPressed("nothing").

- an inbox token for a coding agent at the main project's deployment, and the live one revoked (FR-XAG2);
- a pull token for the first machine of the list, and the live one revoked (FR-RMN1);
- a hand-off into a running session, only when a session of a coding agent is seen on a project of the copy;
- a nudge sent again, only when one was withdrawn, or delivered and unanswered for 30 minutes, or never delivered;
- a reply to an agent's answer, only when a nudge was answered.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_areas import _main  # the main project, or NotPressed in an empty home
from write_sweep_args import NotPressed, _projects

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"
AGENT = "claude-code"


def inbox_new(f: Any) -> Found:
    p = _main(f)
    return None, {"agent": AGENT, "place": f"{p.pid}:prod", "projects": [p.pid], "days": 7}


def inbox_live(f: Any) -> Found:
    from kernel import ask_inbox

    live = [t for t in ask_inbox.listed(f) if t.get("state") == "live"]
    if not live:
        raise NotPressed("nothing", "a live inbox token")
    return None, {"id": live[0]["id"], "why": REASON}


def pull_new(f: Any) -> Found:
    from kernel import machines

    rows = machines.listed(f)
    if not rows:
        raise NotPressed("nothing", "a machine in Settings, Machines")
    p = _main(f)
    return p, {"machine": rows[0]["name"], "projects": [p.pid], "tools": [AGENT], "days": 7}


def pull_live(f: Any) -> Found:
    from kernel import nudge_pull

    live = [t for t in nudge_pull.listed(f) if t.get("state") == "live"]
    if not live:
        raise NotPressed("nothing", "a live pull token")
    return _main(f), {"id": live[0]["id"], "why": REASON}


def session_running(f: Any) -> Found:
    from kernel import handoff_live

    for p in _projects(f):
        hit = next((s for s in handoff_live.sessions(p)
                    if (s.get("reach") or {}).get("level") not in ("unreachable", "by_ask")), None)
        if hit:
            return p, {"to": hit["harness"], "session": hit["short"]}
    raise NotPressed("nothing", "a running session of a coding agent on a project of the copy")


def _nudge(match: Callable[[dict[str, Any], str], bool], what: str) -> Callable[[Any], Found]:
    def resolve(f: Any) -> Found:
        from kernel import nudge

        now = f.clock.stamp()
        for p in _projects(f):
            hit = next((n for n in nudge.listed(p) if match(n, now)), None)
            if hit:
                return p, {"nudge": hit["id"]}
        raise NotPressed("nothing", what)
    return resolve


def _again(n: dict[str, Any], now: str) -> bool:
    from kernel import nudge_track

    return nudge_track.can_resend(n, now) is not None


def _answered(n: dict[str, Any], now: str) -> bool:
    return bool((n.get("answer") or {}).get("id"))


def _reply(f: Any) -> Found:
    p, args = _nudge(_answered, "a nudge an agent answered")(f)
    return p, args | {"text": f"Thanks: {REASON} replies to the answer."}


DELIVERY: dict[str, Callable[[Any], Found]] = {
    "issue_ask_inbox": inbox_new, "revoke_ask_inbox": inbox_live,
    "issue_pull_token": pull_new, "revoke_pull_token": pull_live,
    "handoff_session": session_running,
    "resend_nudge": _nudge(_again, "a nudge withdrawn, never delivered, or delivered and unanswered for 30 min"),
    "reply_nudge": _reply,
}

__all__ = ["DELIVERY"]
