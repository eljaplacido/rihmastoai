"""Development as it happens on the command line (FR-DEV3, FR-DEV4): the same answers as the cockpit's views.

    rihmasto devlive now [--project PID] [--window now|24h|7d]     who works on what, where, now
    rihmasto devlive machines                                      each machine's reading level and why
    rihmasto devlive pull MACHINE                                  read it now over ssh (records nothing)
    rihmasto devlive reading MACHINE --on|--off [--harness H ...] [--words summary|none] [--whose NAME]
                             [--interpreter python3|python|py] --person ... --persona developer|it
    rihmasto devlive token-new MACHINE [--project PID ...] [--days N] --person ... --persona developer|it
    rihmasto devlive token-list
    rihmasto devlive token-revoke DR-xxxxxx [--why W] --person ... --persona developer|it
    rihmasto devlive import MACHINE FILE.jsonl --person ... --persona developer|it
    rihmasto devlive map PID --machine M --folder PATH [--remove] --person ... --persona developer|it
    rihmasto devlive forget MACHINE --person ... --persona developer|it
    rihmasto devlive probe [--save PATH]                           the probe's file, or (no --save) its events here

A refusal is one line and exit 2, as `rihmasto asks`.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.people import PERSONAS

Args = argparse.Namespace


def _signed(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
    p.add_argument("--person", required=True, help="who signs the change (a person's name)")
    p.add_argument("--persona", required=True, choices=PERSONAS, help="the persona it is signed with (developer or it)")
    return p


def add_parsers(sub: Any) -> None:
    d = sub.add_parser("devlive", help="development as it happens on every machine (FR-DEV3)"
                       ).add_subparsers(dest="sub", required=True)
    now = d.add_parser("now", help="who works on what, where, now")
    now.add_argument("--project", default=None)
    now.add_argument("--window", choices=("now", "24h", "7d"), default="24h")
    now.add_argument("--json", action="store_true")
    d.add_parser("machines", help="each machine's reading level and why").add_argument("--json", action="store_true")
    d.add_parser("pull", help="read a machine's development now over ssh (records nothing)").add_argument("machine")
    r = d.add_parser("reading", help="turn reading a machine's development on or off")
    r.add_argument("machine")
    on = r.add_mutually_exclusive_group(required=True)
    on.add_argument("--on", dest="on", action="store_true")
    on.add_argument("--off", dest="on", action="store_false")
    r.add_argument("--harness", action="append", default=None)
    r.add_argument("--words", choices=("summary", "none"), default="summary")
    r.add_argument("--whose", default=None)
    r.add_argument("--interpreter", choices=("python3", "python", "py"), default=None)
    _signed(r)
    t = _signed(d.add_parser("token-new", help="a relay token for a machine, shown once"))
    t.add_argument("machine")
    t.add_argument("--project", action="append", default=None)
    t.add_argument("--days", type=int, default=None)
    d.add_parser("token-list", help="the relay tokens: machine, scope, expiry, last use")
    rv = d.add_parser("token-revoke", help="revoke a relay token")
    rv.add_argument("id")
    rv.add_argument("--why", default="")
    _signed(rv)
    imp = d.add_parser("import", help="import the probe's --print output for a machine")
    imp.add_argument("machine")
    imp.add_argument("file")
    _signed(imp)
    mp = d.add_parser("map", help="make a folder on a machine a project's")
    mp.add_argument("pid")
    mp.add_argument("--machine", required=True)
    mp.add_argument("--folder", required=True)
    mp.add_argument("--remove", action="store_true")
    _signed(mp)
    _signed(d.add_parser("forget", help="forget a machine's development reading")).add_argument("machine")
    d.add_parser("probe", help="save the probe's file, or print its events here").add_argument("--save", default=None)


def _now(f: Any, a: Args) -> dict[str, Any]:
    from kernel import devlive_across, devlive_view

    if a.project:
        return devlive_view.project_view(f.project(a.project), window=a.window)
    return devlive_across.across(f, window=a.window, persona="developer")


def _probe(f: Any, a: Args) -> dict[str, Any]:
    from kernel import devprobe, store

    text = Path(devprobe.__file__).read_text(encoding="utf-8")
    if a.save:
        store.write_text(Path(a.save), text)
        return {"saved": a.save, "said": f"The probe is saved at {a.save}: run it there with python devprobe.py "
                                         "--print > dev.jsonl, then import that file."}
    return {"events": devprobe.collect({"since": None})}


def _import(f: Any, a: Args) -> dict[str, Any]:
    from kernel import devlive_remote

    return devlive_remote.import_lines(f, a.machine, Path(a.file).read_bytes(), person=a.person, persona=a.persona)


def _lazy(module: str, call: Callable[[Any, Any, Args], Any]) -> Callable[[Any, Args], Any]:
    return lambda f, a: call(__import__(f"kernel.{module}", fromlist=["_"]), f, a)


COMMANDS: dict[str, Callable[[Any, Args], Any]] = {
    "devlive now": _now,
    "devlive machines": _lazy("devlive", lambda m, f, a: {"machines": m.machines_view(f)}),
    "devlive pull": _lazy("devlive_remote", lambda m, f, a: m.pull(f, a.machine, force=True)),
    "devlive reading": _lazy("devlive_reading", lambda m, f, a: m.set_reading(
        f, a.machine, on=a.on, person=a.person, persona=a.persona, harnesses=a.harness, words=a.words,
        whose=a.whose, interpreter=a.interpreter)),
    "devlive token-new": _lazy("devlive_tokens", lambda m, f, a: m.issue(
        f, machine=a.machine, projects=a.project, days=a.days, person=a.person, persona=a.persona)),
    "devlive token-list": _lazy("devlive_tokens", lambda m, f, a: {"tokens": m.listed(f)}),
    "devlive token-revoke": _lazy("devlive_tokens", lambda m, f, a: m.revoke(f, a.id, person=a.person,
                                                                              persona=a.persona, why=a.why)),
    "devlive import": _import,
    "devlive map": _lazy("devlive_reading", lambda m, f, a: m.map_folder(
        f.project(a.pid), machine=a.machine, path=a.folder, person=a.person, persona=a.persona, remove=a.remove)),
    "devlive forget": _lazy("devlive_store", lambda m, f, a: m.forget(f, a.machine, person=a.person,
                                                                      persona=a.persona)),
    "devlive probe": _probe,
}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    """The commands, each printing its answer with ``show``; a refusal is one line and exit 2."""
    from kernel.devcli import runners

    return runners(show, COMMANDS)


__all__ = ["COMMANDS", "add_parsers", "handlers"]
