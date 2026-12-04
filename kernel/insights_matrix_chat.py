"""Ask Rihma about now vs should by perspective, by rule from the records (FR-INS2-AC-2): guide, don't describe.

- "how does security stand across my projects?", "now vs should for compliance", "how is CI/CD doing here?": the
  worst cells of that perspective (kernel/insights/matrix.py), each project (or, inside a project, each code area)
  with its reason;
- "which areas of <project> need what?": the project's code areas with what each needs, worst first.

The next step is the first cell's own: Rihma's fix proposed as ``apply_fixes`` (signed once), else the operation
that sets the perspective up (``run_assessment``, ``align_scan``), else Take me there to its evidence. The answer
takes the person to the lens on Insights.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import scorecard
from kernel.insights import matrix as kmatrix
from kernel.scorecard import STATES
from kernel.work_structures import plural

PERSPECTIVE_WORDS = (("security", r"security|tietoturva"), ("cicd", r"ci ?/ ?cd|\bci\b|pipelines?"),
                     ("maintenance", r"maintenance|maintainab\w*"), ("compliance", r"compliance|licen[cs]es?"),
                     ("architecture", r"architecture"), ("tests", r"own tests|\btest suites?\b"),
                     ("infra", r"infra\w*|\bit checks\b"), ("trace", r"spec (and|&) trace|traceab\w*|\btrace\b"))
STAND = re.compile(r"\b(how (does|do|is|are) (the |our |my |its )?[\w /&-]{2,30}? (stand|stands)\b|"
                   r"now (vs\.?|versus|against) (what it )?should (for|on|in)\b|across (my|our|the|all|every) "
                   r"projects\b|(stand|stands) across\b)", re.I)
AREAS = re.compile(r"\bwhich (code )?areas (of|in) [\w '.-]{1,60}? (need|needs|lack)\b|\bwhat (does|do) (each|the) "
                   r"(code )?areas? (of|in) [\w '.-]{1,60}? need\b", re.I)
SHOWN = 4


def perspective_in(question: str) -> str | None:
    return next((k for k, word in PERSPECTIVE_WORDS if re.search(word, question, re.I)), None)


def _route(project: Any, persona: str) -> str:
    from kernel import insights_lens

    lens = insights_lens.lens_of(persona)
    return f"#/p/{project.pid}/insights?lens={lens}" if project is not None else f"#/insights?lens={lens}"


def _out(text: str, route: str, propose: list[dict[str, Any]], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "insights_perspective"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["insights_perspective"]}


def _step(factory: Any, found: dict[str, Any], persona: str) -> tuple[str, list[dict[str, Any]]]:
    """The first cell's next step: Rihma's fix, else the operation that sets it up, else its evidence."""
    from kernel import assistant_ops, fixes_hub
    from kernel.insights_chat import _fix_proposal

    row, col, cell = found["row"], found["column"], found["cell"]
    try:
        project = factory.project(row["project"])
    except KeyError:
        project = None
    if cell.get("fix"):
        fix = next((f for f in fixes_hub.suggest(factory, project) if f["id"] == cell["fix"]), None)
        made = _fix_proposal(factory, fix, persona, project) if fix else []
        if fix and made:
            return f"Next: {fix['title']} on {row['title']}, signed once.", made
    op = cell.get("op")
    if op in ("run_assessment", "align_scan") and project is not None:
        p = assistant_ops.proposal(factory, op, {}, persona=persona, project=project,
                                   summary=f"{assistant_ops.label(op)} ({row['title']})")
        if p:
            return f"Next: {assistant_ops.label(op).lower()} for {row['title']}: {col['label']} is not set up.", [p]
    href = cell.get("evidence_href") or "#/insights"
    return (f"Next: open {col['label']} of {row['title']} ({cell['reason'] or cell['label']}).",
            [{"action": "open", "args": {"route": href}, "why": f"{col['label']}: {row['title']}",
              "project": row["project"]}])


def _said(found: dict[str, Any], with_column: bool) -> str:
    c = found["cell"]
    head = f"{found['column']['label']} " if with_column else ""
    return f"- {found['row']['title']}: {head}{c['label']}" + (f" ({c['reason']})" if c["reason"] else "")


def _fine(factory: Any, empty: dict[str, Any] | None, head: str, route: str, persona: str,
          pid: str | None) -> dict[str, Any]:
    """Nothing to act on: as it should be only when something was measured ok; else not measured, with the first
    cell's reason and its step (not measured is never said to be fine)."""
    if empty is None:
        return _out(f"{head}: everything measured is as it should be.", route, [], pid)
    step, propose = _step(factory, empty, persona)
    why = empty["cell"]["reason"] or "no record"
    return _out(f"{head}: not measured, so nothing is said to be fine ({why}).\n{step}", route, propose, pid)


def perspective_answer(factory: Any, project: Any, persona: str, key: str) -> dict[str, Any]:
    """One perspective's worst cells, across projects or across one project's areas, and the first one's step."""
    m = kmatrix.matrix(factory, project, persona)
    label = dict(kmatrix.PERSPECTIVES)[key]
    bad = kmatrix.worst_cells(m, key=key)
    where = (project.meta.get("title") or project.pid) if project is not None else plural(len(m["rows"]), "project")
    route = _route(project, persona)
    if not bad:
        return _fine(factory, kmatrix.unmeasured(m, key=key), f"{label} on {where}", route, persona,
                     project.pid if project is not None else None)
    counts: dict[str, int] = {}
    for b in bad:
        word = STATES[b["cell"]["state"]]["word"]
        counts[word] = counts.get(word, 0) + 1
    lines = [f"{label} on {where}: {len(bad)} to act on (" + ", ".join(f"{n} {w}" for w, n in counts.items()) + ")."]
    lines += [_said(b, False) for b in bad[:SHOWN]]
    step, propose = _step(factory, bad[0], persona)
    return _out("\n".join([*lines, step]), route, propose, project.pid if project is not None else None)


def areas_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """A project's code areas, each with what it needs, worst first."""
    m = kmatrix.matrix(factory, project, persona)
    title = project.meta.get("title") or project.pid
    areas = [r for r in m["rows"] if r["kind"] == "area"]
    route = _route(project, persona)
    if not areas:
        return _out(f"{title}'s code was not read by area yet: read its code areas first (Data and context), then "
                    "each area says what it needs.", route, [], project.pid)
    needing = [(r, kmatrix.worst_cells(m, row=r["key"])) for r in areas]
    needing = sorted(((r, cells) for r, cells in needing if cells), key=lambda x: scorecard.RANK[x[0]["worst"]])
    if not needing:
        empty = kmatrix.unmeasured({"rows": areas, "columns": m["columns"]})
        return _fine(factory, empty, f"The code areas of {title}", route, persona, project.pid)
    lines = [f"{plural(len(needing), 'code area')} of {title} need something:"]
    lines += [f"- {r['label']}: " + "; ".join(f"{c['column']['label']} {c['cell']['label']}" for c in cells[:3])
              for r, cells in needing[:6]]
    step, propose = _step(factory, needing[0][1][0], persona)
    return _out("\n".join([*lines, step]), route, propose, project.pid)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A perspective's or a project's areas' now vs should, or None when the question is not that."""
    from kernel.insights_chat import _here

    q = str(question or "")
    if AREAS.search(q):
        here = _here(factory, project, q)
        return areas_answer(factory, here, persona) if here is not None else None
    key = perspective_in(q)
    if key is None or not STAND.search(q):
        return None
    here = None if re.search(r"\bacross (my|our|the|all|every) projects\b", q, re.I) else _here(factory, project, q)
    return perspective_answer(factory, here, persona, key)


__all__ = ["answer", "areas_answer", "perspective_answer", "perspective_in"]
