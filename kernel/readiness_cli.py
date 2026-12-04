"""Readiness, a tab's own now vs should, where a project lives and Cynefin on the command line (FR-RDY1, FR-TAB1,
FR-WHR1-AC-7, FR-CYN1).

    rihmasto readiness show <pid> [--json]          each area now, should, why and where it is set
    rihmasto readiness all [--json]                 every project, worst first
    rihmasto readiness expect <area> <level> [--project PID] --reason R --person P --persona X
                                                    what a project (or every project) should have; ``inherit`` gives
                                                    the area back to the wider scope
    rihmasto readiness undo [--project PID] --person P --persona X      the last change in that scope, put back
    rihmasto readiness compare <pid> <view> [--json]                    a tab's records against its target
    rihmasto where show <pid> [--json]              where it lives: folders, origin, branches, CI, deploy, sessions
    rihmasto where which <folder> [--json]          which project a folder belongs to
    rihmasto cynefin show <pid> [--json]            the proposed kind of problem (advice only) and the agreement
    rihmasto cynefin confirm <pid> <domain> [--note N] --person P --persona X

Each prints its answer in a line or a few (``--json``: its record). A refusal is one line and exit 2, as `rihmasto
dev`.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel.asks_cli import _signed  # --person and --persona, required
from kernel.cynefin import DOMAINS
from kernel.readiness import AREAS, LEVELS

Args = argparse.Namespace


def _json(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
    p.add_argument("--json", action="store_true")
    return p


def add_parsers(sub: Any) -> None:
    r = sub.add_parser("readiness", help="each area now against what the project should have (FR-RDY1)"
                       ).add_subparsers(dest="sub", required=True)
    _json(r.add_parser("show", help="one project's six areas")).add_argument("pid")
    _json(r.add_parser("all", help="every project, worst first"))
    e = r.add_parser("expect", help="set what a project (or every project) should have (signed)")
    e.add_argument("area", choices=AREAS)
    e.add_argument("level", choices=(*LEVELS, "inherit"))
    e.add_argument("--project", dest="pid", default=None)
    e.add_argument("--reason", default="")
    _signed(e)
    u = r.add_parser("undo", help="put back the last change in that scope (signed)")
    u.add_argument("--project", dest="pid", default=None)
    _signed(u)
    c = _json(r.add_parser("compare", help="a tab's records against its target"))
    c.add_argument("pid")
    c.add_argument("view")
    w = sub.add_parser("where", help="where a project lives, and which project a folder is (FR-WHR1)"
                       ).add_subparsers(dest="sub", required=True)
    _json(w.add_parser("show", help="one project's folders, origin, branches, CI, deploy, sessions")).add_argument(
        "pid")
    _json(w.add_parser("which", help="which project a folder belongs to")).add_argument("folder")
    y = sub.add_parser("cynefin", help="what kind of problem a project is, advice only (FR-CYN1)"
                       ).add_subparsers(dest="sub", required=True)
    _json(y.add_parser("show", help="the proposal, the last confirmation and the agreement")).add_argument("pid")
    cf = y.add_parser("confirm", help="keep or change the proposal (signed)")
    cf.add_argument("pid")
    cf.add_argument("domain", choices=DOMAINS)
    cf.add_argument("--note", default="")
    _signed(cf)


def _show(f: Any, a: Args) -> dict[str, Any]:
    from kernel import readiness_score

    t = readiness_score.table(f, f.project(a.pid))
    lines = [f"{r['word']}: now {r['now'] or 'not measured'}, should be {r['should']} ({r['source']})"
             for r in t["rows"]]
    return t | {"said": t["said"] + "\n" + "\n".join(lines)}


def _all(f: Any, a: Args) -> dict[str, Any]:
    from kernel import readiness_score

    got = readiness_score.across(f)
    lines = [f"{p['title']}: {p['short']} of 6 areas under" for p in got["projects"]]
    return got | {"said": "\n".join(lines) or "No project yet."}


def _scope(f: Any, a: Args) -> Any:
    return f.project(a.pid) if a.pid else None


def _expect(f: Any, a: Args) -> dict[str, Any]:
    from kernel import readiness_override as ro

    out = ro.set_level(f, _scope(f, a), a.area, a.level, person=a.person, persona=a.persona, reason=a.reason)
    return out | {"said": out["said"] if out.get("changed") else "Nothing changed: " + out["said"]}


def _undo(f: Any, a: Args) -> dict[str, Any]:
    from kernel import readiness_override as ro

    return ro.undo(f, _scope(f, a), person=a.person, persona=a.persona)


def _compare(f: Any, a: Args) -> dict[str, Any]:
    from kernel import tab_compare

    got = tab_compare.compare(f.project(a.pid), a.view)
    return got | {"said": got.get("line") or got["why"]}


def _where(f: Any, a: Args) -> dict[str, Any]:
    from kernel import where_view

    v = where_view.view(f.project(a.pid))
    return v | {"said": v.get("said") or v.get("why")}


def _which(f: Any, a: Args) -> dict[str, Any]:
    from kernel import where_view

    got = where_view.which(f, a.folder)
    said = (f"{got['folder']} belongs to {got['title']} ({got['pid']})" if got.get("pid")
            else f"{got.get('folder') or a.folder}: {got['why']}")
    return got | {"said": said}


def _cynefin(f: Any, a: Args) -> dict[str, Any]:
    from kernel import cynefin

    v = cynefin.view(f.project(a.pid))
    p = v["proposed"]
    return v | {"said": f"Looks {p['domain']} (advice only): {'; '.join(p['reasons'])}. {v['agreement']['why']}."}


def _confirm(f: Any, a: Args) -> dict[str, Any]:
    from kernel import cynefin

    out = cynefin.confirm(f.project(a.pid), a.domain, person=a.person, persona=a.persona, note=a.note)
    c = out["confirmed"]
    return out | {"said": f"Confirmed as {c['chosen']} (proposed {c['proposed']}); nothing is gated by it."}


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "readiness show": _show, "readiness all": _all, "readiness expect": _expect, "readiness undo": _undo,
    "readiness compare": _compare, "where show": _where, "where which": _which, "cynefin show": _cynefin,
    "cynefin confirm": _confirm,
}


def _command(name: str, show: Callable[[Any], Any], say: Callable[..., Any] | None) -> Callable[[Any, Args], int]:
    """One command: its answer's words, or its record with ``--json``; a refusal is one line, exit 2."""
    from kernel import devcli

    def go(f: Any, a: Args) -> int:
        words = say is not None and not getattr(a, "json", False)
        out = (lambda res: say(res.get("said", res))) if words and say is not None else show
        return devcli._run(out, name, COMMANDS[name])(f, a)
    return go


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command of this module, keyed as the command line names it."""
    return {name: _command(name, show, say) for name in COMMANDS}
