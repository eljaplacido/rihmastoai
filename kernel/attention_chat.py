"""Ask Rihma which project needs attention, by rule from the records (FR-STA1-AC-15, AC-16; kernel/attention.py).

- "which project should I look at first?", "which project is most at risk?", "which project needs me most?",
  "mikä projekti tarvitsee huomiota?": the top five projects by real problems, each with up to three reasons and its
  first next step; the first one's fix proposed (``apply_fixes``) when Rihma has one, else Take me there;
- "what needs attention here?", "what needs attention on Shop?": the same for one project, its problems in order;
- "scan the stale projects", "scan every project": one signed ``apply_fixes`` {fixes: [status.scan], projects}
  proposed, so the scan runs as one batch visible on Jobs (projects never scanned or over a week old; "every" is
  every live project with a folder to read).

"Which project needs attention first?" stays the portfolio's (kernel/portfolio_chat.py, FR-PFL1). Take me there
opens the Projects page's "Needs attention first" strip (project_attention), or the project's Overview (its next
step) inside one.
"""

from __future__ import annotations

import re
from typing import Any

ACROSS = re.compile(r"\bwhich project(s)? (should (i|we) look at first|(is|are) most at risk|needs? (me|us) most|"
                    r"(is|are) in the most trouble|needs? the most attention)\b|"
                    r"\bwhich projects? needs? attention\b(?!\s+first\b)|"
                    r"\bmikä projekti tarvitsee huomiota\b|"
                    r"\bmitkä projektit tarvitsevat huomiota\b", re.I)
HERE = re.compile(r"\bwhat needs (my |our )?attention (here|now|in this project|(on|in|for) (?P<name>[\w .'-]{2,60}?))"
                  r"\s*\??\s*$", re.I)
SCAN = re.compile(r"\bscan (the |all (the )?)?(stale|old|out[- ]of[- ]date) projects\b|\bscan (every|all|each) "
                  r"(of my |my )?projects?\b|\bscan all of them\b", re.I)
CONTROL = "project_attention"
SHOWN = 5


def _shape(text: str, route: str, propose: list[dict[str, Any]], pid: str | None, rows: list[str],
           control: str = CONTROL) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["project_attention"], "attention": rows}


def _scan(factory: Any, persona: str, pids: list[str], why: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    if not pids:
        return []
    p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": ["status.scan"], "projects": pids,
                                                        "background": True},
                               persona=persona, summary=f"Scan {len(pids)} project(s), signed once")
    return [p | {"why": why}] if p else []


def scan_answer(factory: Any, question: str, persona: str) -> dict[str, Any]:
    """One signed scan batch: the stale projects, or every live project with a folder to read."""
    from kernel import attention, project_scan

    every = not re.search(r"stale|old|out[- ]of[- ]date", question, re.I)
    if every:
        pids = [p.pid for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived")
                and project_scan.readable(p)]
    else:
        pids = attention.needs_attention(factory, persona)["stale"]
    what = "every project with a folder to read" if every else "the projects never scanned or over a week old"
    if not pids:
        return _shape(f"Nothing to scan: no {'project has a folder here' if every else 'project is stale'}.",
                      "#/projects", [], None, [])
    text = (f"I can scan {what} ({len(pids)}) as one batch, signed once; it runs on Jobs while you go on, and each "
            "project's Board and status are read again.")
    return _shape(text, "#/projects", _scan(factory, persona, pids, "Read their folders and agents again"), None,
                  pids, control="portfolio_scan")


def _lines(got: dict[str, Any], project: Any) -> list[str]:
    lines = [got["line"]]
    if project is not None and got["rows"]:
        lines += [f"{n}. {r['said']}" for n, r in enumerate(got["rows"][0]["items"][:SHOWN], 1)]
        return lines
    for n, r in enumerate(got["rows"][:SHOWN], 1):
        lines.append(f"{n}. {r['title']}: {'; '.join(r['reasons'])}" + (f" (+{r['more']} more)" if r["more"] else "")
                     + f". Next: {r['next']['label']}.")
    return lines


def _first_step(factory: Any, persona: str, first: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The first row's step proposed: its scan as a signed batch when an old picture is the worst, else Open."""
    if first is None:
        return []
    if first["fix"] == "status.scan" and first["worst"] == "scan":
        return _scan(factory, persona, [first["project"]], "Its picture is old: read it again")
    return [{"action": "open", "args": {"route": first["next"]["route"]}, "why": first["next"]["label"],
             "project": first["project"]}]


def _scope(factory: Any, q: str, project: Any, here: Any) -> tuple[Any, bool]:
    """(the project asked about or None for every project, whether the question is this answer's): "what needs
    attention here / on Shop" is the open or named project; a name that is no project is another area's."""
    from kernel.assistant_howto import named_project

    if not here:
        return None, True
    named = named_project(factory, q, None)
    if here.group("name") and named is None:
        return None, False
    return named or (project if project is not None and not project.pid.startswith("_") else None), True


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Which project (or what here) needs attention, ranked with its next step; None when not asked."""
    from kernel import attention

    q = str(question or "")
    if SCAN.search(q):
        return scan_answer(factory, q, persona)
    here = HERE.search(q)
    if not (here or ACROSS.search(q)):
        return None
    scope, theirs = _scope(factory, q, project, here)
    if not theirs:
        return None              # "what needs attention on the live map" is the map's own answer
    got = attention.needs_attention(factory, persona, scope)
    lines = _lines(got, scope)
    first = got["rows"][0] if got["rows"] else None
    propose = _first_step(factory, persona, first)
    pid = scope.pid if scope is not None else None
    route = f"#/p/{pid}/overview" if pid else "#/projects"
    if first is not None:
        lines.append(f"Next: {first['next']['label']} ({first['next']['route']}).")
    return _shape("\n".join(lines), route, propose, pid, [r["project"] for r in got["rows"]],
                  control=CONTROL if pid is None else "next_step")     # inside a project: its Overview's next step


__all__ = ["ACROSS", "HERE", "SCAN", "answer", "scan_answer"]
