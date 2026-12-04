"""Following deployments on the command line (FR-DPL3).

    rihmasto deployments list [<pid>] [--json]                 what is deployed where (all projects, or one)
    rihmasto deployments show <pid> <name> [--json]            up, deployed commit and version, when, drift, failures
    rihmasto deployments follow <pid> <name> --environment ENV [--url U] [--private] [--label L]
              [--reader KIND:k=v,k=v ...] [--branch B] [--max-behind N] [--every 15m|off] --person P --persona X
    rihmasto deployments unfollow <pid> <name> --person P --persona X
    rihmasto deployments check <pid> [<name>] --person P --persona X     read now (all followed when no name)
    rihmasto deployments changes <pid> <name> [--commit SHA] [--json]    not deployed yet; is SHA live there
    rihmasto deployments suggest <pid> [--json]                what Rihmasto found it could follow

Each prints its answer in a line or a few (``--json``: its record). A refusal is one line and exit 2, as `rihmasto
dev`.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel.asks_cli import _signed  # --person and --persona, required

Args = argparse.Namespace
EVERY = ("5m", "15m", "1h", "6h", "1d", "off")


def add_parsers(sub: Any) -> None:
    d = sub.add_parser("deployments", help="follow where a project already runs: up, which version, drift (FR-DPL1)"
                       ).add_subparsers(dest="sub", required=True)
    ls = d.add_parser("list", help="what is deployed where (all projects, or one)")
    ls.add_argument("pid", nargs="?", default=None)
    ls.add_argument("--json", action="store_true")
    show = d.add_parser("show", help="one followed deployment: up, deployed, when, drift, failures")
    show.add_argument("pid")
    show.add_argument("name")
    show.add_argument("--json", action="store_true")
    f = d.add_parser("follow", help="follow a deployment, or change one (signed)")
    f.add_argument("pid")
    f.add_argument("name")
    f.add_argument("--environment", required=True)
    f.add_argument("--url", default=None)
    f.add_argument("--private", action="store_true", default=None)
    f.add_argument("--label", default=None)
    f.add_argument("--reader", action="append", default=None, help="KIND:k=v,k=v (repeat; at most 4)")
    f.add_argument("--branch", default=None)
    f.add_argument("--max-behind", type=int, default=None)
    f.add_argument("--every", choices=EVERY, default=None)
    _signed(f)
    un = d.add_parser("unfollow", help="stop following a deployment (signed)")
    un.add_argument("pid")
    un.add_argument("name")
    _signed(un)
    ck = d.add_parser("check", help="read followed deployments now (signed)")
    ck.add_argument("pid")
    ck.add_argument("name", nargs="?", default=None)
    _signed(ck)
    ch = d.add_parser("changes", help="what is not deployed yet; whether a commit is live there")
    ch.add_argument("pid")
    ch.add_argument("name")
    ch.add_argument("--commit", default=None)
    ch.add_argument("--json", action="store_true")
    sg = d.add_parser("suggest", help="what Rihmasto found it could follow")
    sg.add_argument("pid")
    sg.add_argument("--json", action="store_true")


def reader_of(text: str) -> dict[str, Any]:
    """``KIND:k=v,k=v`` as a reader's settings."""
    kind, _, rest = str(text or "").partition(":")
    out: dict[str, Any] = {"kind": kind.strip()}
    for pair in [p for p in rest.split(",") if p.strip()]:
        key, sep, value = pair.partition("=")
        if not sep:
            raise ValueError(f"a reader's setting is key=value, got {pair!r}")
        out[key.strip()] = value.strip()
    return out


def _fields(a: Args) -> dict[str, Any]:
    fields = {"name": a.name, "environment": a.environment, "url": a.url, "private": a.private, "label": a.label,
              "readers": [reader_of(r) for r in a.reader] if a.reader else None, "branch": a.branch,
              "max_behind": a.max_behind, "every": a.every}
    return {k: v for k, v in fields.items() if v is not None}


def _list(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_view

    if a.pid:
        out = deploy_view.describe(f.project(a.pid))
        return {"project": a.pid, "said": out["line"], "rows": out["rows"]}
    rows = deploy_view.across(f)
    said = "; ".join(f"{r['title']}: {r['environment']} {r['state']}" + (f", runs {r['runs']}" if r["runs"] else "")
                     for r in rows) or "No project follows a deployment yet."
    return {"said": said, "rows": rows}


def _row(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_follow, deploy_view

    project = f.project(a.pid)
    spec = deploy_follow.get(project, a.name)
    if spec is None:
        raise ValueError(f"{a.pid} follows no deployment named {a.name!r}")
    return deploy_view._rows(project)[[s["name"] for s in deploy_follow.listed(project)].index(spec["name"])]


def _show(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_chat

    row = _row(f, a)
    return {"said": deploy_chat._state_line(row), "row": row}


def _check(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_follow, deploy_ssh
    from kernel.checks import store

    project = f.project(a.pid)
    names = [a.name] if a.name else [s["name"] for s in deploy_follow.listed(project)]
    if not names:
        raise ValueError(f"{a.pid} follows no deployment")
    with deploy_ssh.asked():                    # a person asked: a machine down a moment ago is tried again
        rows = [store.run(project, f"deployment:{n}", person=a.person, persona=a.persona, via="cli") for n in names]
    return {"said": "; ".join(f"{r['verdict']}: {r['summary']}" for r in rows), "results": rows}


def _changes(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_drift, deploy_follow

    project = f.project(a.pid)
    spec = deploy_follow.get(project, a.name)
    if spec is None:
        raise ValueError(f"{a.pid} follows no deployment named {a.name!r}")
    deployed = (_row(f, a).get("details") or {}).get("deployed")
    out = deploy_drift.changes(project, spec, deployed)
    said = out["said"] + "".join(f"\n  {c['sha']} {c['subject']}" for c in out["commits"])
    if a.commit:
        live = deploy_drift.contains(project, a.commit, (deployed or {}).get("commit") or "")
        out["live"] = live
        said += f"\n{a.commit[:12]} is " + ("live there" if live else "not live there" if live is False
                                            else "not measured there (no commit read, or no copy of the code here)")
    return out | {"said": said}


def _suggest(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_discover

    out = deploy_discover.suggest(f.project(a.pid), refresh=True)
    said = "; ".join(f"{s['fields']['name']} ({s['fields']['environment']}): {s['why']}"
                     for s in out["suggestions"]) or "Nothing found to follow."
    return out | {"said": said + (f" {out['note']}" if out.get("note") else "")}


def _follow(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_follow

    out = deploy_follow.follow(f.project(a.pid), _fields(a), person=a.person, persona=a.persona)
    return out | {"said": ("Following " if out["followed"] else "Changed ") + f"{a.name}: its check {out['check']} "
                          f"reads it {out['deployment']['every'] or 'when asked'}."}


def _unfollow(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deploy_follow

    out = deploy_follow.unfollow(f.project(a.pid), a.name, person=a.person, persona=a.persona)
    return out | {"said": f"Stopped following {a.name}; its past readings keep their record."}


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "deployments list": _list, "deployments show": _show, "deployments follow": _follow,
    "deployments unfollow": _unfollow, "deployments check": _check, "deployments changes": _changes,
    "deployments suggest": _suggest,
}


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command prints its answer's words, or its record with ``--json``; a refusal is one line, exit 2."""
    from kernel import devcli

    def printer(a_json: bool) -> Callable[[Any], Any]:
        return show if a_json or say is None else (lambda res: say(res.get("said", res)))

    def make(name: str) -> Callable[[Any, Args], int]:
        def go(f: Any, a: Args) -> int:
            return devcli._run(printer(bool(getattr(a, "json", False))), name, COMMANDS[name])(f, a)
        return go

    return {name: make(name) for name in COMMANDS}
