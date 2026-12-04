"""`rihmasto insights since | matrix | causes | causes-resolve`: what changed, the perspectives grid and the open
incidents by cause, on the command line (CO-7, FR-INS2-AC-12; the cockpit's /api/projects/<pid>/insights/since,
/api/insights/matrix, /api/incidents/causes and its resolve route).

    rihmasto insights since <pid> [--json]
    rihmasto insights matrix [<pid>] [--persona P] [--json]
    rihmasto insights causes [<pid>] [--json]
    rihmasto insights causes-resolve <group> --note N [--anyway] [--project P] --person NAME --persona P

A project whose id is one of these words is named with --project, as with export. Reading writes nothing; a cell or
an assessment not measured is said as not measured, never 0. ``causes-resolve`` is signed: it resolves every open
incident of one cause group with one signature (kernel/incident_causes.py), an incident whose check still fails
staying open with why unless --anyway with a note.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

WORDS = ("since", "matrix", "causes", "causes-resolve")
STATE_WORDS = {"na": "not applicable", "gap": "missing", "not_measured": "not measured", "look": "needs a look",
               "failing": "failing", "ok": "ok", "suggested": "suggested", "unavailable": "unavailable"}
Args = argparse.Namespace


class PidOrGroup(argparse.Action):
    """The second positional: the cause group for ``causes-resolve`` (so the command acts on the factory, never on a
    project named like the group), else the project."""

    def __call__(self, parser: Any, ns: Args, values: Any, option_string: str | None = None) -> None:
        if getattr(ns, "target", None) == "causes-resolve":
            ns.group = values
            setattr(ns, self.dest, None)
        else:
            setattr(ns, self.dest, values)


def add_arguments(p: Any) -> None:
    """The options these commands add to the insights parser; --person is absent unless given, so a read is never
    signed."""
    from kernel.people import PERSONAS

    p.add_argument("--persona", choices=PERSONAS, help="matrix: the persona's perspectives first; causes-resolve: "
                                                       "who signs")
    p.add_argument("--person", default=argparse.SUPPRESS, help="causes-resolve: the person who signs")
    p.add_argument("--note", default="", help="causes-resolve: why (needed with --anyway)")
    p.add_argument("--anyway", action="store_true", help="causes-resolve: close those whose check still fails too")


def _project(factory: Any, a: Args, pid: str | None) -> Any:
    return factory.project(pid) if pid and pid != "_factory" else None


def since_text(s: dict[str, Any]) -> str:
    if s["state"] != "measured":
        return s["line"]
    lines = [s["line"]]
    for kind in ("new", "resolved", "severity_changed", "unmeasured"):
        for i in s[kind]:
            lines.append(f"  {kind.replace('_', ' ')}: {i['title']} ({i['severity'] or 'unrated'})")
    return "\n".join(lines)


def matrix_text(m: dict[str, Any]) -> str:
    lines = [m["line"]]
    for r in m["rows"]:
        states = [r["cells"][c["key"]]["state"] for c in m["columns"]]
        cells = ", ".join(f"{c['label']}: {STATE_WORDS.get(st, st)}"
                          for c, st in zip(m["columns"], states, strict=True))
        lines.append(f"  {r['label']}: {cells}")
    return "\n".join(lines)


def causes_text(rows: list[dict[str, Any]]) -> str:
    from kernel import incident_causes

    lines = [incident_causes.line(rows)]
    for g in rows:
        still = f"; {len(g['still_failing'])} still failing" if g["still_failing"] else ""
        lines.append(f"  {g['id']}: {g.get('title') or g.get('label') or g['id']} - {g['count']} open "
                     f"({g['realness_said']}, {g['age_said']}{still})")
    return "\n".join(lines)


def run(factory: Any, a: Args, pid: str | None, emit: Callable[[Any], None], say: Callable[[str], Any]) -> int:
    """One of the four commands; ``pid`` is the project the command names (--project, or its positional)."""
    from kernel import incident_causes, insights_since
    from kernel.insights import matrix

    if a.target == "since":
        if not pid:
            raise ValueError("insights since names a project: rihmasto insights since <pid>")
        out: Any = insights_since.since(factory.project(pid))
        text: Callable[[Any], str] = since_text
    elif a.target == "matrix":
        out, text = matrix.matrix(factory, _project(factory, a, pid), a.persona), matrix_text
    elif a.target == "causes":
        _project(factory, a, pid)
        rows = incident_causes.groups(factory, pid=pid)
        out, text = {"line": incident_causes.line(rows), "groups": rows}, lambda o: causes_text(o["groups"])
    else:
        return _resolve(factory, a, emit, say)
    if a.json:
        emit(out)
    else:
        say(text(out))
    return 0


def _resolve(factory: Any, a: Args, emit: Callable[[Any], None], say: Callable[[str], Any]) -> int:
    from kernel import incident_causes

    group = getattr(a, "group", None)
    if not group:
        raise ValueError("name the cause group: rihmasto insights causes-resolve <group> --note N --person P "
                         "--persona P")
    person = getattr(a, "person", None)
    if not person or not a.persona:
        raise ValueError("resolving incidents is signed: name --person and --persona")
    project = a.project or None
    if project:
        factory.project(project)
    out = incident_causes.resolve(factory, group, person=person, persona=a.persona, note=a.note, anyway=a.anyway,
                                  project=project)
    if a.json:
        emit(out)
    else:
        say(out.get("said") or f"resolved {len(out.get('resolved') or [])}")
    return 0


__all__ = ["WORDS", "PidOrGroup", "add_arguments", "run"]
