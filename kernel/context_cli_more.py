"""More of `rihmasto context` (kernel/context_cli.py, FR-CTX2): what each agent knows, how fresh, how deep, across.

    rihmasto context reach <pid> [--persona P] [--json]    kinds of knowledge x each agent's context pack
    rihmasto context lanes <pid> [--days N] [--json]       a lane per source, with commits since each read
    rihmasto context depth <pid> [--action A --offset N] [--json]
                                                           how deep its folder was read; one segment's files
    rihmasto context coverage [--persona P] [--archived] [--json]
                                                           knowledge coverage across projects

Each prints the same read model as its cockpit route (cockpit/knowledge_routes.py): the JSON with ``--json``, else
plain lines that say Not measured with why where the model does, never 0. Reading writes nothing.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from typing import Any

from kernel.people import PERSONAS

Args = argparse.Namespace


def add(cs: Any) -> None:
    """Add the four reads to the ``context`` subparsers."""
    from kernel.context_depth import ACTIONS
    from kernel.context_lanes import WINDOW_DAYS

    r = cs.add_parser("reach", help="what each agent knows: kinds of knowledge x context packs")
    r.add_argument("pid")
    r.add_argument("--persona", choices=PERSONAS)
    r.add_argument("--json", action="store_true")
    la = cs.add_parser("lanes", help="a lane per source, with the commits since each read")
    la.add_argument("pid")
    la.add_argument("--days", type=int, default=WINDOW_DAYS)
    la.add_argument("--json", action="store_true")
    d = cs.add_parser("depth", help="how deep the project's folder was read, or one segment's files")
    d.add_argument("pid")
    d.add_argument("--action", choices=list(ACTIONS), help="list this segment's files, a page at a time")
    d.add_argument("--offset", type=int, default=0)
    d.add_argument("--json", action="store_true")
    c = cs.add_parser("coverage", help="knowledge coverage across projects")
    c.add_argument("--persona", choices=PERSONAS)
    c.add_argument("--archived", action="store_true", help="the archived projects too")
    c.add_argument("--json", action="store_true")


def reach_lines(out: dict[str, Any]) -> list[str]:
    lines = [out["line"]]
    for col in out["packs"]:
        lines.append(f"  {col['label']}: not measured ({col['unavailable']})" if col.get("unavailable") else
                     f"  {col['label']}: {col['tokens']:,} of {col['budget']:,} tokens"
                     + (", over budget" if col.get("over_budget") else ""))
    for g in out["gaps"]:
        lines.append(f"  held, not given: {g['label']} ({g['held']['count']} in {g['held']['path']}) -> "
                     + ", ".join(g["labels"]))
    return lines


def lanes_lines(out: dict[str, Any]) -> list[str]:
    lines = [out["line"]]
    for r in out["rows"]:
        lines.append(f"  {r['label']}: not measured ({r['chip']})" if r["tone"] == "nm" else
                     f"  {r['label']}: {r['chip']}")
    return lines


def depth_lines(out: dict[str, Any]) -> list[str]:
    if "files" in out:          # one segment's files
        lines = [f"{out['label']}: {out['total']} file(s), from {out['offset'] + 1}"
                 if out["total"] else f"{out['label']}: none"]
        lines += [f"  {f['path']}" + (f" ({f['why']})" if f.get("why") else "") for f in out["files"]]
        return lines + ([out["note"]] if out.get("note") else [])
    lines = [out["said"]]
    lines += [f"  {s['label']}: {s['count']}" for s in out.get("segments") or []]
    return lines + [f"  Next: {h['label']}" for h in (out.get("how") or [])[:1]]


def coverage_lines(out: dict[str, Any]) -> list[str]:
    lines = [out["line"]]
    for r in out["rows"]:
        cells = [f"{c['label']}" + (" (not measured)" if c.get("state") == "not_measured" else "")
                 for c in r["cells"].values()]
        lines.append(f"  {r['title']}: " + ", ".join(cells))
    return lines


def _say(emit: Callable[[Any], None], a: Args, out: dict[str, Any], lines: Callable[[dict[str, Any]], list[str]]) \
        -> None:
    if getattr(a, "json", False):
        emit(out)
    else:
        sys.stdout.write("\n".join(lines(out)) + "\n")


def _depth(f: Any, a: Args) -> dict[str, Any]:
    from kernel import context_depth

    project = f.project(a.pid)
    if a.action:
        return context_depth.files(project, a.action, offset=max(0, a.offset))
    return context_depth.depth(project) | {"project": a.pid}


def handlers(emit: Callable[[Any], None]) -> dict[str, Callable[[Any, Args], Any]]:
    from kernel import context_coverage, context_lanes, context_reach

    return {
        "context reach": lambda f, a: _say(emit, a, context_reach.reach(f, f.project(a.pid), persona=a.persona),
                                           reach_lines),
        "context lanes": lambda f, a: _say(emit, a, context_lanes.lanes(f.project(a.pid), days=max(1, a.days)),
                                           lanes_lines),
        "context depth": lambda f, a: _say(emit, a, _depth(f, a), depth_lines),
        "context coverage": lambda f, a: _say(emit, a, context_coverage.coverage(f, a.persona, archived=a.archived,
                                                                                 wait=True), coverage_lines),
    }


__all__ = ["add", "handlers"]
