"""Cloud and remote agents' outputs on the command line (FR-CLD1, FR-CLD2).

    rihmasto cloud list <pid> [--window 24h|7d|30d]          the view (reads, records nothing)
    rihmasto cloud waiting                                   every project's outputs waiting on a person
    rihmasto cloud show <pid> <output>                       one output with its trail (pr-12, branch-claude/x)
    rihmasto cloud follow <pid> --person P --persona X       read and record now
    rihmasto cloud identities [<pid>]                        who counts as an agent: shipped, all projects, this one
    rihmasto cloud declare [<pid>] [--platform] --name N [--kind K] [--harness H] [--label-text L] [--login L ...]
                           [--label L ...] [--trailer T ...] [--branch-prefix B ...] [--session-link URL ...]
                           [--workflow W ...] [--operator PERSON] --person P --persona X
    rihmasto cloud forget [<pid>] [--platform] --name N --person P --persona X
    rihmasto cloud ignore <pid> --name N [--off] --person P --persona X
    rihmasto cloud reply <pid> <output> --text T [--draft] --person P --persona X

``--platform`` (no project) changes who counts as an agent for all projects. A refusal is one line and exit 2.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel import asks_cli, cloud_agents, cloud_follow, cloud_reply, cloud_rules

Args = argparse.Namespace
MATCH_FLAGS = (("login", "logins"), ("label", "labels"), ("trailer", "trailers"), ("branch_prefix", "branch_prefixes"),
               ("session_link", "session_links"), ("workflow", "workflows"))


_signed = asks_cli._signed           # --person and --persona, as every signed command


def _scoped(p: argparse.ArgumentParser) -> None:
    p.add_argument("pid", nargs="?", default=None, help="the project (leave out with --platform)")
    p.add_argument("--platform", action="store_true", help="for all projects")
    p.add_argument("--name", required=True, help="the agent's name, such as nightly-bot")


def add_parsers(sub: Any) -> None:
    c = sub.add_parser("cloud", help="what cloud and remote agents did on a project (FR-CLD1, FR-CLD2)"
                       ).add_subparsers(dest="sub", required=True)
    ls = c.add_parser("list", help="the project's agent outputs: pull requests, branches, commits")
    ls.add_argument("pid")
    ls.add_argument("--window", choices=list(cloud_agents.WINDOWS), default="24h")
    c.add_parser("waiting", help="every project's agent outputs waiting on a person")
    show = c.add_parser("show", help="one output with its trail")
    show.add_argument("pid")
    show.add_argument("output", help="pr-12, commit-<sha>, branch-<name> or run-<id>")
    follow = c.add_parser("follow", help="read and record what the cloud agents did now")
    follow.add_argument("pid")
    _signed(follow)
    c.add_parser("identities", help="who counts as an agent").add_argument("pid", nargs="?", default=None)
    declare = c.add_parser("declare", help="count an account, label, trailer, branch prefix or workflow as an agent")
    _scoped(declare)
    declare.add_argument("--kind", choices=cloud_rules.KINDS, default="coding_agent")
    declare.add_argument("--harness", default=None, help="claude-code, codex, copilot, or custom")
    declare.add_argument("--label-text", default=None, help="the name shown, such as 'Nightly bot'")
    for flag, _ in MATCH_FLAGS:
        declare.add_argument("--" + flag.replace("_", "-"), action="append", default=None, dest=flag)
    declare.add_argument("--operator", default=None, help="the person it works for")
    _signed(declare)
    forget = c.add_parser("forget", help="no longer count a declared identity as an agent")
    _scoped(forget)
    _signed(forget)
    ignore = c.add_parser("ignore", help="say an agent is not an agent on this project (--off: it is again)")
    ignore.add_argument("pid")
    ignore.add_argument("--name", required=True)
    ignore.add_argument("--off", action="store_true")
    _signed(ignore)
    reply = c.add_parser("reply", help="reply to the agent on its pull request (in a team: drafted to paste)")
    reply.add_argument("pid")
    reply.add_argument("output")
    reply.add_argument("--text", required=True)
    reply.add_argument("--draft", action="store_true", help="draft it to paste, never post")
    _signed(reply)


def _scope(f: Any, a: Args) -> tuple[Any, str]:
    if a.platform == bool(a.pid):
        raise ValueError("name a project, or --platform for all projects (one of them)")
    return (None if a.platform else f.project(a.pid)), ("platform" if a.platform else "project")


def _declare(f: Any, a: Args) -> dict[str, Any]:
    project, scope = _scope(f, a)
    identity = {"name": a.name, "kind": a.kind, "harness": a.harness, "label": a.label_text, "operator": a.operator,
                "match": {key: getattr(a, flag) for flag, key in MATCH_FLAGS if getattr(a, flag)}}
    return cloud_rules.declare(f, project, identity, scope=scope, person=a.person, persona=a.persona)


def _forget(f: Any, a: Args) -> dict[str, Any]:
    project, scope = _scope(f, a)
    return cloud_rules.forget(f, project, a.name, scope=scope, person=a.person, persona=a.persona)


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "cloud list": lambda f, a: cloud_agents.view(f.project(a.pid), a.window),
    "cloud waiting": lambda f, a: cloud_agents.across(f),
    "cloud show": lambda f, a: cloud_agents.detail(f.project(a.pid), a.output),
    "cloud follow": lambda f, a: cloud_follow.follow(f.project(a.pid), person=a.person, persona=a.persona,
                                                     via="command line"),
    "cloud identities": lambda f, a: cloud_rules.identities(f, f.project(a.pid) if a.pid else None),
    "cloud declare": _declare,
    "cloud forget": _forget,
    "cloud ignore": lambda f, a: cloud_rules.ignore(f, f.project(a.pid), a.name, on=not a.off, person=a.person,
                                                    persona=a.persona),
    "cloud reply": lambda f, a: cloud_reply.reply(f.project(a.pid), a.output, a.text, person=a.person,
                                                  persona=a.persona, post=not a.draft),
}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    """The commands, each printing its answer with ``show``; a refusal is one line and exit 2, as `rihmasto dev`."""
    from kernel import devcli

    return devcli.runners(show, COMMANDS)


__all__ = ["COMMANDS", "add_parsers", "handlers"]
