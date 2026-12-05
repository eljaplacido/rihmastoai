"""Work and asks delivered to agents where they are, on the command line (FR-SWM2, FR-LND1-AC-10, FR-XAG2, FR-RMN1).

    rihmasto agent-delivery sessions PID [--to TOOL]                the running sessions to hand off into, with reach
    rihmasto agent-delivery handoff PID --to TOOL --session ID [--task T-002] --person ... --persona ...
    rihmasto agent-delivery resend PID N-0003 [--session ID] --person ... --persona ...
    rihmasto agent-delivery reply PID N-0003 --text T --person ... --persona ...
    rihmasto agent-delivery holders PID                             who holds each task now
    rihmasto agent-delivery inbox-list                              the inbox tokens (never a token)
    rihmasto agent-delivery inbox-issue --agent A --place MACHINE|PID:ENV [--project PID ...] [--days N]
                                 --person ... --persona developer|it
    rihmasto agent-delivery inbox-revoke XQ-xxxxxx [--why W] --person ... --persona developer|it
    rihmasto agent-delivery pull-tokens                             the pull tokens for remote hooks (never a token)
    rihmasto agent-delivery pull-token-issue --machine M [--project PID ...] [--tool claude-code ...] [--days N]
                                      --person ... --persona developer|it
    rihmasto agent-delivery pull-token-revoke NP-xxxxxx [--why W] --person ... --persona developer|it
    rihmasto agent-delivery remote-hook                             print the remote hook (kernel/nudge_remote_hook.py)
    rihmasto agent-delivery poller                                  print the ask poller (tools/rihma_ask_poller.py)

A refusal is one line and exit 2, as `rihmasto asks`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.asks_cli import _signed

Args = argparse.Namespace
ROOT = Path(__file__).resolve().parent.parent


def add_parsers(sub: Any) -> None:
    d = sub.add_parser("agent-delivery", help="hand-offs into sessions, nudges again, inboxes, remote hooks (FR-SWM2)"
                       ).add_subparsers(dest="sub", required=True)
    s = d.add_parser("sessions", help="the running sessions a hand-off can go into")
    s.add_argument("pid")
    s.add_argument("--to", default=None)
    ho = d.add_parser("handoff", help="send a hand-off's brief into one running session")
    ho.add_argument("pid")
    ho.add_argument("--to", required=True)
    ho.add_argument("--session", required=True)
    ho.add_argument("--task", default=None, help="the task or change it hands off (default: the next one)")
    _signed(ho)
    for name, words in (("resend", "send a nudge again"), ("reply", "reply to an agent's answer to a nudge")):
        p = d.add_parser(name, help=words)
        p.add_argument("pid")
        p.add_argument("nudge")
        if name == "resend":
            p.add_argument("--session", default=None)
        else:
            p.add_argument("--text", required=True)
        _signed(p)
    d.add_parser("holders", help="who holds each task now").add_argument("pid")
    d.add_parser("inbox-list", help="the inbox tokens")
    ii = d.add_parser("inbox-issue", help="an inbox token for an agent at a place, shown once")
    ii.add_argument("--agent", required=True)
    ii.add_argument("--place", required=True)
    ii.add_argument("--project", dest="projects", action="append", default=None)
    ii.add_argument("--days", type=int, default=None)
    _signed(ii)
    for name in ("inbox-revoke", "pull-token-revoke"):
        rv = d.add_parser(name, help="revoke a token")
        rv.add_argument("id")
        rv.add_argument("--why", default="")
        _signed(rv)
    d.add_parser("pull-tokens", help="the pull tokens for remote hooks")
    pi = d.add_parser("pull-token-issue", help="a pull token for a machine's remote hook, shown once")
    pi.add_argument("--machine", required=True)
    pi.add_argument("--project", dest="projects", action="append", default=None)
    pi.add_argument("--tool", action="append", default=None)
    pi.add_argument("--days", type=int, default=None)
    _signed(pi)
    d.add_parser("remote-hook", help="print the remote hook's file")
    d.add_parser("poller", help="print the ask poller's file")


def _handoff(f: Any, a: Args) -> dict[str, Any]:
    from kernel import handoff_live

    p = f.project(a.pid)
    hit = handoff_live.target(p, a.to, a.session)
    return handoff_live.deliver(p, to=a.to, session=hit["short"], change=a.task, person=a.person, persona=a.persona)


def _holders(f: Any, a: Args) -> dict[str, Any]:
    from kernel import task_holder

    held = task_holder.holders(f.project(a.pid))
    return {"project": a.pid, "holders": held, "said": [task_holder.said(t, h) for t, h in held.items()]}


def _file(rel: str) -> Callable[[Any, Args], dict[str, Any]]:
    def go(f: Any, a: Args) -> dict[str, Any]:
        sys.stdout.write((ROOT / rel).read_text(encoding="utf-8"))
        return {"printed": rel}
    return go


def _commands() -> dict[str, Callable[[Any, Args], Any]]:
    from kernel import ask_inbox, handoff_live, nudge_pull, nudge_track

    return {
        "agent-delivery sessions": lambda f, a: {"sessions": handoff_live.sessions(f.project(a.pid), a.to)},
        "agent-delivery handoff": _handoff,
        "agent-delivery resend": lambda f, a: nudge_track.resend(f.project(a.pid), a.nudge, person=a.person,
                                                          persona=a.persona, session=a.session),
        "agent-delivery reply": lambda f, a: nudge_track.reply(f.project(a.pid), a.nudge, a.text, person=a.person,
                                                        persona=a.persona),
        "agent-delivery holders": _holders,
        "agent-delivery inbox-list": lambda f, a: {"tokens": ask_inbox.listed(f)},
        "agent-delivery inbox-issue": lambda f, a: ask_inbox.issue(f, agent=a.agent, place=a.place, projects=a.projects,
                                                            days=a.days, person=a.person, persona=a.persona),
        "agent-delivery inbox-revoke": lambda f, a: ask_inbox.revoke(f, a.id, person=a.person, persona=a.persona,
                                                              why=a.why),
        "agent-delivery pull-tokens": lambda f, a: {"tokens": nudge_pull.listed(f)},
        "agent-delivery pull-token-issue": lambda f, a: nudge_pull.issue(f, machine=a.machine, projects=a.projects,
                                                                  tools=a.tool, days=a.days, person=a.person,
                                                                  persona=a.persona),
        "agent-delivery pull-token-revoke": lambda f, a: nudge_pull.revoke(f, a.id, person=a.person, persona=a.persona,
                                                                    why=a.why),
    }


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    from kernel import devcli

    out = devcli.runners(show, _commands())
    for name, rel in (("remote-hook", "kernel/nudge_remote_hook.py"), ("poller", "tools/rihma_ask_poller.py")):
        out["agent-delivery " + name] = devcli._run(lambda _: None, "agent-delivery " + name, _file(rel))
    return out


__all__ = ["add_parsers", "handlers"]
