"""Machines, asks between agents and machines, and the reachability doctor on the command line (FR-XAG1, FR-RCH1).

    rihmasto machines list
    rihmasto machines add NAME --reach ssh|https|hand [--address A] [--os windows|linux|macos] [--agent NAME ...]
                          [--note N] [--alias NAME ...] [--label LABEL ...] --person ... --persona developer|it
    rihmasto machines remove NAME --person ... --persona developer|it
    rihmasto reach TARGET                       test a machine, a project's working copy, an https:// address or
                                                github: the verdict, the fix, and a drafted ask (records nothing)
    rihmasto reach VALUE [--kind K] [--place P] [--project PID] [--persona P] [--strict]
                                                any typed connection before it is saved (FR-RCH2): an ssh address, a
                                                repository address, a folder, host:port; --strict exits 0 works,
                                                3 needs a fix, 4 not measured
    rihmasto reach --all PID [--persona P] [--strict]    every typed connection of a project (FR-RCH3)
    rihmasto reach --places                     where connections are typed in the cockpit, with their scope
    rihmasto asks list [--project PID]          what waits on other agents (all projects, or one)
    rihmasto asks put <pid> --to AGENT --text T [--why W] [--expects E] [--machine M] [--days N]
                          --person ... --persona ...
    rihmasto asks copy <pid> AK-0001 --person ... --persona ...      the message for the other agent (delivered)
    rihmasto asks answer <pid> AK-0001 --text T --person ... --persona ...   file the answer that came back
    rihmasto asks withdraw <pid> AK-0001 --person ... --persona ...
    rihmasto asks link <pid> AK-0001 [--hours N] [--base URL] --person ... --persona ...  a reply link, shown once

A refusal is one line and exit 2, as `rihmasto dev`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from typing import Any

from kernel import asks, hitl_links, machines, reach
from kernel.people import PERSONAS

Args = argparse.Namespace
LOCAL_BASE = "http://127.0.0.1:8787"


def _signed(p: argparse.ArgumentParser) -> None:
    p.add_argument("--person", required=True)
    p.add_argument("--persona", required=True, choices=PERSONAS)


def _ask(p: argparse.ArgumentParser) -> None:
    p.add_argument("pid")
    p.add_argument("aid", help="the ask's id, such as AK-0001")
    _signed(p)


def add_parsers(sub: Any) -> None:
    m = sub.add_parser("machines", help="the machines your agents and working copies are on (FR-XAG1)"
                       ).add_subparsers(dest="sub", required=True)
    m.add_parser("list", help="every machine, how it is reached, its system and agents")
    add = m.add_parser("add", help="add a machine, or change the one of that name")
    add.add_argument("name")
    add.add_argument("--reach", choices=machines.REACH, default=None)
    add.add_argument("--address", default=None, help="an ssh alias or user@host, or an https:// address")
    add.add_argument("--os", choices=machines.SYSTEMS, default=None)
    add.add_argument("--agent", action="append", default=None, help="an agent that runs there (repeat)")
    add.add_argument("--note", default=None)
    add.add_argument("--alias", action="append", default=None,
                     help="another name it goes by, such as the ssh host in a repository's address (repeat)")
    add.add_argument("--label", action="append", default=None,
                     help="a label only its self-hosted CI runner has, such as build-box (repeat)")
    _signed(add)
    rm = m.add_parser("remove", help="remove a machine")
    rm.add_argument("name")
    _signed(rm)
    r = sub.add_parser("reach", help="test a connection: the verdict, the fix and a drafted ask (FR-RCH1, FR-RCH2)")
    r.add_argument("target", nargs="?", default=None, help="a machine, a project id, github, or any typed address "
                   "(an ssh or repository address, https://..., a folder, host:port)")
    _conn_options(r)
    a = sub.add_parser("asks", help="asks to agents on this and other machines (FR-XAG1)"
                       ).add_subparsers(dest="sub", required=True)
    a.add_parser("list", help="what waits on other agents").add_argument("--project", default=None)
    put = a.add_parser("put", help="put a question to a named agent")
    put.add_argument("pid")
    put.add_argument("--to", required=True)
    put.add_argument("--text", required=True)
    put.add_argument("--why", default="")
    put.add_argument("--expects", default="")
    put.add_argument("--machine", default=None)
    put.add_argument("--days", type=int, default=None)
    _signed(put)
    copy_p = a.add_parser("copy", help="the message for the other agent, to paste there")
    _ask(copy_p)
    copy_p.add_argument("--plain", action="store_true", help="print only the paste-ready message text, not JSON")
    answer = a.add_parser("answer", help="file the answer that came back")
    _ask(answer)
    answer.add_argument("--text", required=True)
    _ask(a.add_parser("withdraw", help="withdraw an ask"))
    link = a.add_parser("link", help="a reply link the other agent answers through, shown once")
    _ask(link)
    link.add_argument("--hours", type=int, default=None)
    link.add_argument("--base", default=LOCAL_BASE, help="where the link points: the cockpit's trusted https front")


def _machine_fields(a: Args) -> dict[str, Any]:
    fields = {"name": a.name, "reach": a.reach, "address": a.address, "os": a.os, "agents": a.agent, "note": a.note,
              "aliases": a.alias, "labels": a.label}
    return {k: v for k, v in fields.items() if v is not None}


def _list(f: Any, a: Args) -> dict[str, Any]:
    if a.project:
        return {"project": a.project, "asks": asks.listed(f.project(a.project))}
    return asks.summary(f)


def _link(f: Any, a: Args) -> dict[str, Any]:
    return asks.reply_link(f.project(a.pid), a.aid, person=a.person, persona=a.persona, base=a.base, hours=a.hours,
                           local=hitl_links.local_only(a.base))


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "machines list": lambda f, a: machines.describe(f),
    "machines add": lambda f, a: machines.add(f, _machine_fields(a), person=a.person, persona=a.persona),
    "machines remove": lambda f, a: machines.remove(f, a.name, person=a.person, persona=a.persona),
    "reach": lambda f, a: _reach(f, a),
    "asks list": _list,
    "asks put": lambda f, a: asks.create(f.project(a.pid), to=a.to, text=a.text, why=a.why, expects=a.expects,
                                         machine=a.machine, days=a.days, person=a.person, persona=a.persona),
    "asks copy": lambda f, a: asks.copy_text(f.project(a.pid), a.aid, person=a.person, persona=a.persona),
    "asks answer": lambda f, a: asks.answer(f.project(a.pid), a.aid, a.text, person=a.person, persona=a.persona),
    "asks withdraw": lambda f, a: asks.withdraw(f.project(a.pid), a.aid, person=a.person, persona=a.persona),
    "asks link": _link,
}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    """The commands, each printing its answer with ``show``; a refusal is one line and exit 2, as `rihmasto dev`."""
    from kernel import devcli

    out: dict[str, Callable[[Any, Args], int]] = {}
    for name in sorted(COMMANDS):          # machines, reach, asks: one refusal is one line, exit 2
        if name == "asks copy":
            def _copy(f: Any, a: Args) -> int:
                def emit(res: Any) -> Any:
                    if getattr(a, "plain", False):
                        sys.stdout.write(str(res["text"]) + "\n")
                        return None
                    return show(res)
                return devcli._run(emit, "asks copy", COMMANDS["asks copy"])(f, a)
            out[name] = _copy
        elif name == "reach":
            out[name] = _strict(show, devcli._run(show, name, COMMANDS[name]))
        else:
            out[name] = devcli._run(show, name, COMMANDS[name])
    return out


# -- Test connection on any typed value (FR-RCH2, FR-RCH3) ------------------------------------------------------------

def _conn_options(r: argparse.ArgumentParser) -> None:
    from kernel import conn_places, conn_test

    r.add_argument("--kind", choices=conn_test.KINDS, default="auto")
    r.add_argument("--place", choices=sorted(conn_places.PLACES), default=None,
                   help="the field it is typed in: its policy applies (default: the place that saves that kind)")
    r.add_argument("--project", default=None, help="the project it is typed for (the upstream's, for --kind origin)")
    r.add_argument("--persona", choices=PERSONAS, default="developer", help="who tests it: narrows what it may test")
    r.add_argument("--strict", action="store_true", help="exit 0 works, 3 needs a fix, 4 not measured (for CI)")
    r.add_argument("--all", dest="all_of", metavar="PID", default=None, help="every typed connection of a project")
    r.add_argument("--places", action="store_true", help="where connections are typed, with their scope")


def _held(f: Any, persona: str, pid: str | None) -> None:
    from kernel import access, solo

    acc = access.load(f)
    if acc.enforced and persona not in solo.held(acc, access.local_identity(acc), pid):
        raise ValueError(f"the {persona} persona is not yours here: test as one you hold (--persona)")


def _reach(f: Any, a: Args) -> dict[str, Any]:
    from kernel import conn_places, conn_test
    from kernel.learn import FACTORY_PID

    if a.places:
        return conn_places.describe(f)
    if a.all_of:
        _held(f, a.persona, a.all_of)
        return conn_places.test_all(f, f.project(a.all_of), persona=a.persona, key="cli")
    t = str(a.target or "").strip()
    if not t:
        raise ValueError("name what to test: a machine, a project, github or any typed address (or --all, --places)")
    doctor = machines.get(f, t) is not None or t.lower() == "github" or (
        t != FACTORY_PID and t in {p.pid for p in f.projects()})
    if doctor and a.kind == "auto" and a.place is None:
        return reach.doctor(f, t)                                  # FR-RCH1, as it was
    _held(f, a.persona, a.project)
    return conn_test.test(f, t, kind=a.kind, place=a.place, project=f.project(a.project) if a.project else None,
                          persona=a.persona, key="cli")


STRICT = {"works": 0, "fix": 3, "not_measured": 4}


def _state(res: dict[str, Any]) -> str:
    if "rows" in res:
        states = {r.get("state") for r in res["rows"]}
        return "fix" if "fix" in states else "not_measured" if "not_measured" in states else "works"
    if "state" in res:
        return str(res["state"])
    return "works" if res.get("ok") else "not_measured" if res.get("verdict") == "hand" else "fix"


def _strict(show: Callable[[Any], Any], plain: Callable[[Any, Args], int]) -> Callable[[Any, Args], int]:
    """``reach``: as FR-RCH1 (exit 0, a refusal 2) unless --strict, which exits by the result's state."""
    def go(f: Any, a: Args) -> int:
        if not getattr(a, "strict", False) or getattr(a, "places", False):
            return plain(f, a)
        from kernel import devcli

        seen: list[dict[str, Any]] = []

        def keep(res: dict[str, Any]) -> Any:
            seen.append(res)
            return show(res)
        code = devcli._run(keep, "reach", COMMANDS["reach"])(f, a)
        return code if code or not seen else STRICT.get(_state(seen[0]), 3)
    return go
