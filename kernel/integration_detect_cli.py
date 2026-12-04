"""`rihmasto integration detected <pid> [--json]`: what the project's code connects to that its plan does not declare
(FR-ITD1-AC-9; kernel/integration_detect.py). Reads only; declaring is `rihmasto integration declare` with the line
it prints, or the cockpit's Declare, signed.

`rihmasto scope reach <surface> [--value V]`, `rihmasto scope gnomon [--check]` and `rihmasto folders unclaimed
[--days N]` are the same platform reads in a terminal (FR-TM3-AC-9/10, FR-PRT1-AC-4).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

Args = argparse.Namespace


def _group(sub: Any, name: str) -> Any:
    """The sub-commands of an existing command group (``integration``, ``scope``), to add one more beside them."""
    parser = sub.choices[name]
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))


def add_parsers(sub: Any) -> None:
    from kernel.scope_reach import SURFACES

    d = _group(sub, "integration").add_parser("detected", help="what the code connects to that the plan does not "
                                                                  "declare, with its evidence")
    d.add_argument("pid")
    d.add_argument("--json", action="store_true", help="the whole reading as JSON")
    scope = _group(sub, "scope")
    r = scope.add_parser("reach", help="which projects a change for all projects would reach, and which keep their own")
    r.add_argument("surface", choices=SURFACES)
    r.add_argument("--value", help="the value to preview (it changes nothing)")
    scope.add_parser("gnomon", help="the Gnomon installed and the latest release").add_argument(
        "--check", action="store_true", help="read the latest release again now (git ls-remote)")
    f = sub.add_parser("folders", help="folders where work happened that no project claims (FR-PRT1)"
                       ).add_subparsers(dest="sub", required=True)
    f.add_parser("unclaimed", help="each with the project it likely belongs to").add_argument(
        "--days", type=int, default=14)


def _proposal_line(pid: str, item: dict[str, Any]) -> str:
    p = item["proposal"]
    creds = "".join(f" --credential {c}" for c in p["credentials"])
    return (f"rihmasto integration declare {pid} --name {p['name']} --kind {p['kind']} --via {p['via']} --access read "
            f"--data-class internal{creds} --person <you> --persona developer")


def detected_text(got: dict[str, Any]) -> list[str]:
    """The reading as lines a person reads in a terminal."""
    pid = got["project"]
    out = [f"{pid}: {len(got['detected_not_declared'])} detected and not declared, "
           f"{len(got['declared_not_seen'])} declared and not seen, {len(got['matched'])} matched"]
    for i in got["detected_not_declared"]:
        out.append(f"  - {i['what']} [{i['key']}] at {', '.join(i['evidence'][:3])}")
        out.append(f"      {_proposal_line(pid, i)}" if i.get("proposal") else f"      {i.get('note', '')}")
    out += [f"  declared, not seen in the code: {d['name']} ({d['kind']})" for d in got["declared_not_seen"]]
    out += [f"  matched: {i['what']} is {i['declared']}" for i in got["matched"]]
    out += [f"  its own face: {i['what']}" for i in got["faces"]]
    out += [f"  not measured: {w}" for w in got["not_measured_why"]]
    if not got["plan_open"]:
        out.append("  the plan is compiled: a declaration is filed as a change (the cockpit's Declare does it)")
    return out


def _detected(f: Any, a: Args, emit: Callable[[Any], None], say: Callable[[str], None]) -> None:
    from kernel import integration_detect

    got = integration_detect.compare(f.project(a.pid))
    if a.json:
        emit(got)
    else:
        for line in detected_text(got):
            say(line)


def _gnomon(f: Any, a: Args) -> dict[str, Any]:
    from kernel import gnomon_latest

    return gnomon_latest.standing(f, gnomon_latest.check(f) if a.check else gnomon_latest.latest(f))


def handlers(emit: Callable[[Any], None], say: Callable[[str], None]) -> dict[str, Callable[[Any, Args], Any]]:
    from kernel import scope_reach, unclaimed_folders

    return {
        "integration detected": lambda f, a: _detected(f, a, emit, say),
        "scope reach": lambda f, a: emit(scope_reach.reach(f, a.surface, a.value)),
        "scope gnomon": lambda f, a: emit(_gnomon(f, a)),
        "folders unclaimed": lambda f, a: emit(unclaimed_folders.candidates(f, days=max(1, min(90, a.days)))),
    }


__all__ = ["add_parsers", "detected_text", "handlers"]
