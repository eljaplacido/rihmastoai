"""`rihmasto official-copy`: a project's official copy on another machine, in a terminal (FR-MCH1, FR-MCH2).

    rihmasto official-copy show <pid> [--json]              where it lives, how and when it was read, last seen,
                                                            its head, branches and work in progress
    rihmasto official-copy read <pid> --person P --persona X [--json]
                                                            read it now, printing each step ("official-copy:
                                                            testing the connection", "... fetching its branches",
                                                            "... reading what is not committed", "... recorded")
    rihmasto official-copy set <pid> --machine NAME|this --path PATH --person P --persona developer [--why TEXT]
    rihmasto official-copy probe --machine NAME --path PATH [--json]      read-only, records nothing

Not measured exits 0 (an answer, not an error); a refusal exits 2 with why. Adopting from a machine is
``rihmasto adopt "Title" --source machine:NAME:PATH ...``; ``rihmasto wip <pid>`` reads the kept reading.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel.asks_cli import _signed  # --person and --persona, required

Args = argparse.Namespace
PREFIX = "official-copy"


def add_parsers(sub: Any) -> None:
    oc = sub.add_parser(PREFIX, help="a project's official copy on another machine, read over ssh (FR-MCH1)"
                        ).add_subparsers(dest="sub", required=True)
    show = oc.add_parser("show", help="where it lives, how and when it was read, its branches and work in progress")
    show.add_argument("pid")
    show.add_argument("--json", action="store_true")
    read = oc.add_parser("read", help="read it now from its machine (read-only there), step by step")
    read.add_argument("pid")
    read.add_argument("--json", action="store_true")
    read.add_argument("--asked-on-record", action="store_true", help=argparse.SUPPRESS)   # the cockpit logged it
    _signed(read)
    move = oc.add_parser("set", help="make a folder on a machine (or this computer) its official copy, signed")
    move.add_argument("pid")
    move.add_argument("--machine", required=True, help="a registered ssh machine's name, or 'this'")
    move.add_argument("--path", required=True)
    move.add_argument("--why", default="")
    _signed(move)
    probe = oc.add_parser("probe", help="check a folder on a machine, read-only: branch, head, origin, uncommitted")
    probe.add_argument("--machine", required=True)
    probe.add_argument("--path", required=True)
    probe.add_argument("--json", action="store_true")


def render(d: dict[str, Any]) -> str:
    """The card as lines."""
    copy, st = d["official"], d["read"]
    where = f"{copy['machine']} at {copy['path']}" if copy["machine"] else f"this computer at {copy['path']}"
    lines = [f"{d['title']}: its official copy is on {where} (scope: this project).", st["said"]]
    head = st.get("head") or {}
    if head.get("branch"):
        lines.append(f"  on {head['branch']}" + (f", {head.get('ahead')} ahead and {head.get('behind')} behind "
                                                   f"{head['tracking']}" if head.get("tracking") else ""))
    if st.get("branches"):
        lines.append("  branches: " + ", ".join(st["branches"][:8]))
    lines += [f"  {c['sha']} {c['at'][:10]} {c['subject']}" for c in st.get("commits") or []]
    if st.get("wip"):
        lines.append("  work in progress: " + str(st["wip"].get("said")))
    lines += [f"  fix {i}. {s}" for i, s in enumerate(st.get("fix") or [], 1)]
    return "\n".join(lines)


def handlers(show: Callable[[Any], Any], echo: Callable[[str], Any] = print) -> dict[str, Callable[[Any, Args], int]]:
    from kernel import machine_copy, machine_fetch, machine_source

    def _out(d: dict[str, Any], as_json: bool) -> None:
        if as_json:
            show(d)
        else:
            echo(render(d))

    def _show(factory: Any, args: Args) -> int:
        d = machine_copy.describe(factory.project(args.pid))
        _out(d, args.json)
        return 0

    def _read(factory: Any, args: Args) -> int:
        project = factory.project(args.pid)
        copy = machine_copy.on_machine(project)
        if copy is None:
            raise ValueError(f"{args.pid}'s official copy is on this computer: nothing to read over ssh")
        if not args.asked_on_record:
            project.log(machine_fetch.ASKED, {"machine": copy["machine"], "person": args.person,
                                              "persona": args.persona})
        machine_fetch.refresh(project, force=True, progress=lambda step: echo(f"{PREFIX}: {step}"))
        d = machine_copy.describe(project)
        _out(d, args.json)
        return 0

    def _set(factory: Any, args: Args) -> int:
        machine = None if args.machine.strip().lower() == "this" else args.machine.strip().lower()
        d = machine_copy.set_official(factory.project(args.pid), machine, args.path, person=args.person,
                                      persona=args.persona, why=args.why)
        echo(render(d))
        return 0

    def _probe(factory: Any, args: Args) -> int:
        got = machine_source.probe(factory, args.machine.strip().lower(), args.path)
        if args.json:
            show(got)
        else:
            echo(got["said"] + "".join(f"\n  fix {i}. {s}" for i, s in enumerate(got.get("fix") or [], 1)))
        return 2 if got["verdict"] == "refused" else 0

    return {f"{PREFIX} show": _show, f"{PREFIX} read": _read, f"{PREFIX} set": _set, f"{PREFIX} probe": _probe}


__all__ = ["add_parsers", "handlers", "render"]
