"""Ask Rihma runs checks again as one job, followed on Jobs (FR-HLT2), by rule.

- "run the failing checks again", "re-run every failing check": every check not ok on Health (on the open project,
  else on every project), one ``run_checks`` proposal;
- "run the checks of <cause> again": that cause's checks on Health's cause board;
- "run all checks on <project>" with no project open, "run all checks on every project", "re-run CI on every
  project": the named project's (or every project's) enabled checks, of the kinds named;
- "how is the check run going?": the batch on Jobs now, item by item, or the last one's outcome.

Each says how many checks on which projects, and the next step: follow it on Jobs, where Stop is. "run all checks"
inside an open project stays kernel/ask_do.py's one run per check.
"""

from __future__ import annotations

import re
from typing import Any

RUN = r"\b(?:run|re-?run|redo|re-?check)\b"
FAILING = re.compile(RUN + r"[^?.!]{0,25}\b(?:failing|failed|red|broken)\s+(?:health\s+)?checks?\b|"
                     + RUN + r"\s+(?:every|each|all)\s+(?:the\s+)?(?:failing|failed)\b", re.I)
EVERY = re.compile(RUN + r"[^?.!]{0,30}\b(?:on|for|across|in)\s+(?:every|each|all(?:\s+the)?)\s+projects?\b|"
                   + RUN + r"[^?.!]{0,30}\beverywhere\b", re.I)
ON = re.compile(RUN + r"\s+(?:all\s+(?:the\s+)?|the\s+|every\s+)?(?:health\s+)?checks?\s+(?:on|for|of)\s+"
                r"(?P<name>[^?.!]{2,60}?)\s*(?:again)?\s*[?.!]?\s*$", re.I)
CAUSE = re.compile(RUN + r"\s+(?:the\s+)?checks?\s+(?:of|for|behind)\s+(?:the\s+cause\s+)?(?P<cause>[^?.!]{3,80}?)"
                   r"\s+again\b", re.I)
GOING = re.compile(r"\bhow\s+(?:is|are)\s+(?:the\s+)?(?:check|checks|health)\s+(?:run|runs|batch|job)\b[^?.!]{0,15}"
                   r"\bgoing\b|\b(?:check|checks)\s+batch\b[^?.!]{0,15}\b(?:status|progress)\b", re.I)


def _named(factory: Any, name: str) -> Any:
    from kernel.assistant_work import named_project

    return named_project(factory, name)


def _proposed(factory: Any, persona: str, project: Any, args: dict[str, Any], pairs: list[tuple[str, str]],
              summary: str, control: str = "health_run_all") -> dict[str, Any]:
    from kernel.health_ops import offered, out, propose

    route = f"#/p/{project.pid}/checks" if project is not None else "#/health"
    if not pairs:
        return out("Nothing fits: no enabled check is there to run again. Health shows each project's checks, and the "
                   "suggested ones to turn on.", route, control)
    projects = sorted({p for p, _ in pairs})
    names = {pid: str(factory.project(pid).meta.get("title") or pid) for pid in projects}
    listed = ", ".join(f"{k} on {names[p]}" for p, k in pairs[:8]) + (f" and {len(pairs) - 8} more" if len(pairs) > 8
                                                                       else "")
    made = [propose(factory, "run_checks", args, persona=persona, project=project, summary=summary)]
    return offered(f"{len(pairs)} check(s) on {len(projects)} project(s): {listed}. They run one after another as one "
                   "job: follow it on Jobs, item by item, where Stop is.", made, route, control)


def failing(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import checks_batch

    pids = [project.pid] if project is not None and not project.pid.startswith("_") else None
    pairs = checks_batch.pairs_for(factory, failing=True, projects=pids)
    scope = project if pids else None
    args = {"failing": True, **({"projects": pids} if pids else {})}
    return _proposed(factory, persona, scope, args, pairs, "Run every failing check again"
                     + (f" on {project.meta.get('title') or project.pid}" if pids else ""), "health_run_cause")


def by_cause(factory: Any, persona: str, said: str) -> dict[str, Any] | None:
    from kernel import checks_batch, health_causes

    low = said.lower().strip()
    found = next((c for c in health_causes.CAUSES.values() if c.id == low.replace(" ", "_") or c.title.lower() == low
                  or low in c.title.lower()), None)
    if found is None:
        return None
    pairs = checks_batch.pairs_for(factory, cause=found.id)
    return _proposed(factory, persona, None, {"cause": found.id}, pairs, f"Run the checks of {found.title} again",
                     "health_run_cause")


def on_projects(factory: Any, persona: str, project: Any, q: str) -> dict[str, Any] | None:
    from kernel import checks_batch
    from kernel.ask_do import named_checks

    kinds = named_checks(q)
    if EVERY.search(q):
        pids = None
        title = "every project"
    else:
        m = ON.search(q)
        named = _named(factory, m.group("name")) if m else None
        if named is None:
            return None
        if project is not None and named.pid == project.pid:
            return None             # the open project's own: one run per check (kernel/ask_do.py)
        pids, title = [named.pid], str(named.meta.get("title") or named.pid)
    pairs = checks_batch.pairs_for(factory, projects=pids, checks=kinds or None)
    args = {**({"projects": pids} if pids else {}), **({"checks": kinds} if kinds else {})}
    scope = factory.project(pids[0]) if pids else None
    return _proposed(factory, persona, scope, args, pairs, f"Run {'the ' + ', '.join(kinds) if kinds else 'all'} "
                     f"checks on {title} as one job")


def going(factory: Any) -> dict[str, Any]:
    from kernel import batch_jobs
    from kernel.health_ops import out

    now = [b for b in batch_jobs.live(factory) if b.get("kind") == "checks" and b.get("state") == "running"]
    if now:
        b = now[0]
        failed = [f"{i['label']}: {i['said'] or i['why']}" for i in b["items"] if i["state"] == "failed"][:4]
        return out(f"{b['title']}: {b['steps_done']} of {b['steps_total']} done" + (f", now {b['now']}" if b.get("now")
                   else "") + (". Failed so far: " + "; ".join(failed) if failed else "") + ". Jobs shows each "
                   "check's step, and Stop.", "#/jobs", "batch_cancel")
    past = [b for b in batch_jobs.past(factory) if b.get("kind") == "checks"]
    if past:
        b = past[0]
        return out(f"No batch of checks runs now. The last ({str(b.get('at'))[:16]}, by {b.get('person')}) ran "
                   f"{len(b['applied'])} check(s), {b['ended']}" + (f"; not run: {'; '.join(b['left'][:3])}"
                                                                     if b["left"] else "") + ".", "#/jobs", None)
    return out("No batch of checks has run yet: \"run the failing checks again\" starts one.", "#/health",
               "health_run_cause")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    if not q:
        return None
    if GOING.search(q):
        return going(factory)
    if (m := CAUSE.search(q)) is not None and (got := by_cause(factory, persona, m.group("cause"))) is not None:
        return got
    if FAILING.search(q):
        return failing(factory, None if EVERY.search(q) else project, persona)
    if EVERY.search(q) or ON.search(q):
        if re.search(r"\bit\s+checks?\b|\bwhat would fail\b", q, re.I):
            return None
        return on_projects(factory, persona, project, q)
    return None


__all__ = ["answer", "failing", "going", "on_projects"]
