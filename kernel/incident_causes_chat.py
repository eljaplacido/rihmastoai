"""Ask Rihma about incidents by cause, by rule from the records (FR-HEAL1-AC-14): guide, don't describe.

- "which incidents share a cause?", "incidents by cause": the open incidents grouped (kernel/incident_causes.py),
  each group with its count, its projects and its age, and the incidents whose check still fails on its last run
  named; the next step is the first group that can be resolved, or the check to run again first;
- "resolve the CI incidents", "close the incidents of the failing tests now that they pass": the group the words
  name, proposed as ``resolve_cause_incidents`` (one signature resolves them all) only when it can be resolved now;
  while its check still fails, ``run_check`` on that check is proposed first, and closing anyway stays a person's
  act with a note saying why. Inside a project (or one the words name) the resolve is of that project's incidents
  only; with no cause named, the step is the worst group's (its failing check run again, else its resolve).

Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.work_structures import plural

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "resolve_cause_incidents": ("Resolve the incidents of one cause", "POST", "/api/incidents/causes/{group}/resolve",
                                ("group", "note"), ("group", "note", "anyway", "project"), "resolve_cause_incidents"),
}
ASK = re.compile(r"\b((which|what) incidents (share|have) (a|the same|one|their) cause|incidents? (by|per) cause|"
                 r"group (the|my|our) incidents|incidents (grouped|that share)|what causes? (the|my|our|these) "
                 r"incidents|mitkä (häiriöt|incidentit) (johtuvat|jakavat))", re.I)
RESOLVE = re.compile(r"\b(resolve|close|clear|settle)\s+(all\s+)?(the\s+|its\s+|my\s+|our\s+)?"
                     r"(?:(?P<before>[\w /.-]{1,40}?)\s+incidents\b|incidents\s+(of|for|from|caused by)\s+"
                     r"(?P<after>[\w /.'-]{1,80}))", re.I)
STOP = frozenset({"the", "of", "now", "that", "it", "they", "passes", "pass", "passing", "all", "my", "its", "for",
                  "from", "a", "an", "cause", "class", "caused", "by", "is", "are", "fixed", "again", "since", "on",
                  "and", "these", "those", "our", "open", "incidents", "incident", "check", "checks"})
SHOWN = 5


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def named(rows: list[dict[str, Any]], said: str) -> dict[str, Any] | None:
    """The group the words name ('the CI incidents', 'of the failing tests'), by its id's parts and its title."""
    want = _words(said)
    if not want:
        return None

    def score(g: dict[str, Any]) -> int:
        parts = set(re.split(r"[._]", g["id"])[1:]) | {w for w in _words(g["title"]) if len(w) >= 3}
        return len(want & parts)

    best = max(rows, key=score, default=None)
    return best if best is not None and score(best) else None


def _line(g: dict[str, Any]) -> str:
    where = ", ".join(f"{p['title']} ({len(p['ids'])})" for p in g["projects"][:3])
    more = f" and {len(g['projects']) - 3} more" if len(g["projects"]) > 3 else ""
    fail = ("; still failing on its last run: " + ", ".join(f"{f['id']} ({f['check']})" for f in g["still_failing"][:3])
            if g["still_failing"] else "")
    return (f"- {g['title']} ({g['realness_said']}): {plural(g['count'], 'incident')} on {where}{more}, "
            f"{g['age_said']}{fail}.")


def _out(text: str, route: str, propose: list[dict[str, Any]], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "resolve_cause_incidents"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["incident_causes"]}


def _resolve(factory: Any, g: dict[str, Any], persona: str, project: Any, note: str) -> dict[str, Any] | None:
    """The resolve of one group, of the project in scope only when there is one (what the answer counted)."""
    from kernel import assistant_ops

    args = {"group": g["id"], "note": note} | ({"project": project.pid} if project is not None else {})
    return assistant_ops.proposal(factory, "resolve_cause_incidents", args, persona=persona, project=project,
                                  summary=f"Resolve {plural(g['count'], 'incident')} of {g['title']}, signed once")


def _rerun(factory: Any, g: dict[str, Any], persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops

    first = g["still_failing"][0]
    try:
        where = factory.project(first["project"])
    except KeyError:
        return None
    return assistant_ops.proposal(factory, "run_check", {"check": first["check"], "project": first["project"]},
                                  persona=persona, project=where,
                                  summary=f"Run {first['check']} again on {where.meta.get('title') or where.pid}")


def _step(factory: Any, g: dict[str, Any], persona: str, project: Any, note: str) -> tuple[str, list[Any]]:
    """The next step for one group: resolve it (signed once) when it can be, else run its failing check again."""
    if g["resolvable"]:
        p = _resolve(factory, g, persona, project, note)
        return (f"Next: confirm and I resolve the {plural(g['count'], 'incident')} of {g['title']}, signed once by "
                "you; what fixed it is proposed as a remedy for next time.", [p] if p else [])
    first = g["still_failing"][0]
    p = _rerun(factory, g, persona)
    return (f"Next: {first['check']} still fails on its last run ({first['id']}), so its incidents stay open: run "
            "it again once the cause is fixed, then resolve them together; or close them anyway on Incidents, "
            "saying why.", [p] if p else [])


def _next_read(rows: list[dict[str, Any]]) -> str:
    """The next step after a read: the first group that can be resolved, else its failing check to run again."""
    first = next((g for g in rows if g["resolvable"]), rows[0])
    if first["resolvable"]:
        return (f"Next: open Incidents and resolve the {plural(first['count'], 'incident')} of {first['title']} "
                "together, signed once.")
    return (f"Next: run {first['still_failing'][0]['check']} again once its cause is fixed; then its incidents "
            "resolve together.")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Incidents by cause, or the resolve of one cause proposed; None when the question is not about them."""
    from kernel import incident_causes

    q = str(question or "")
    acting = RESOLVE.search(q)
    if not acting and not ASK.search(q):
        return None
    from kernel.insights_chat import _here

    here = _here(factory, project, q)            # the project the words name, else the open one (never Rihmasto's)
    pid = here.pid if here is not None else None
    rows = incident_causes.groups(factory, pid=pid)
    route = f"#/p/{pid}/incidents" if pid else "#/incidents"
    if not rows:
        return _out("No open incident" + (" here" if pid else "") + ": nothing to group by cause.", route, [], pid)
    lines = [incident_causes.line(rows)] + [_line(g) for g in rows[:SHOWN]]
    if acting:
        g = named(rows, acting.group("before") or acting.group("after") or "")
        if g is None:                             # no cause named: the worst group's step (its check run, or resolve)
            g = rows[0]
            lines.append(f"No cause named, so the worst first: {g['title']}. Name another cause to act on it instead.")
        step, propose = _step(factory, g, persona, here, note=f"Resolved by cause through Ask Rihma: {q[:200]}")
        return _out("\n".join([*lines, step]), route, propose, pid)
    return _out("\n".join([*lines, _next_read(rows)]), route, [], pid)


__all__ = ["OPS", "answer", "named"]
