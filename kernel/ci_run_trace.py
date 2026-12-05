"""One CI run traced (FR-AUM1-AC-14): a run Health's CI check read, by its id ``ci:{pid}:{run id}``.

CI runs are not ledger records: Health's CI check (kernel/checks/ci.py) reads the latest runs and keeps them in the
project's CI run history (kernel/ci_run_history.py), each with its GitHub run id, event, branch, commit and page.
``trace`` reads one back as the same steps an automation's run has:

1. **why it exists**: the workflow file and its folder (the Automations map's CI item);
2. **what fired it**: the event and the branch;
3. **where**: the item's runner and place;
4. **outcome**: the run's conclusion as a verdict (running before it finished);
5. **commit**: the commit it ran on;
6. **what read it**: Health's CI check, when it last read the runs (the GitHub API or gh);
7. **output**: the log is kept on GitHub, with the run's page as its link;
8. **next step**: Health's CI cause and fix when it failed, else nothing to do.

It returns ``kernel/automation_trace.trace``'s shape plus ``url``. Reading only; KeyError for a run not kept.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import ci_run_history as hist

RUN = re.compile(r"ci:(?P<pid>[^:\s]{1,90}):(?P<gid>[A-Za-z0-9_-]{1,40})\Z")
TONE = {"passed": "good", "failed": "critical", "not measured": "nm", "running": "neutral"}


def _step(icon: str, text: str, *, at: Any = None, href: str | None = None, tone: str | None = None) -> dict[str, Any]:
    return {"icon": icon, "text": text, "at": at, "href": href, "tone": tone, "id": None}


def find(factory: Any, run: str) -> tuple[Any, dict[str, Any]]:
    """The project and the kept run; KeyError when it is not a CI run id or no history keeps it."""
    m = RUN.match(str(run))
    if not m:
        raise KeyError(f"{run!r} is not a CI run (ci:project:run)")
    project = factory.project(m.group("pid"))
    row = next((r for r in hist.load(project) if hist._run_id(project.pid, r) == run), None)
    if row is None:
        raise KeyError(f"the CI run {run} is not in {project.pid}'s CI run history (it keeps {hist.MAX_DAYS} days)")
    return project, row


def _workflow(project: Any, row: dict[str, Any]) -> dict[str, Any] | None:
    from kernel.ci_workflow_runs import _mine

    return next((w for w in hist.workflows(project) if _mine(row, {"name": w["name"], "file": w["file"]})), None)


def _read_by(project: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Health's CI check's latest result and its key, or (None, None) when it never ran."""
    from kernel.checks import store as cstore

    keys = [k for k in cstore.enabled(project) if k.split(":")[0] == "ci"]
    rows = sorted(((r, k) for k in keys for r in cstore.results(project, k, 1)), key=lambda x: str(x[0].get("at")))
    return rows[-1] if rows else (None, keys[0] if keys else None)


def _next(project: Any, verdict: str, last: dict[str, Any] | None) -> dict[str, Any]:
    from kernel import health_causes as hc

    if verdict != "failed":
        return _step("check", "Nothing to do: it ran as it should" if verdict == "passed" else
                     f"Nothing to do yet: it is {verdict}", tone="good" if verdict == "passed" else "nm")
    cause = hc.of(hc.classify(project, dict(last or {}, kind="ci", verdict="failed"))) if last else None
    if cause is None:
        return _step("hammer", "It failed on GitHub: open the run for its failing job, then fix and push",
                     tone="critical")
    return _step("hammer", f"{cause.title}: {cause.fix}", href=f"#/p/{project.pid}/checks",
                 tone="critical" if cause.realness == "real" else "nm")


def _name(row: dict[str, Any], w: dict[str, Any] | None) -> str:
    return str(row.get("workflow") or row.get("name") or (w or {}).get("name") or "CI")


def _why(project: Any, row: dict[str, Any], w: dict[str, Any] | None) -> dict[str, Any]:
    if w is None:
        return _step("flag", f"Why it exists: the workflow {_name(row, w)} on GitHub (its file is not in the folders "
                     "read here)")
    return _step("flag", f"Why it exists: the workflow {w['file']} in {w.get('folder') or 'the repository'}",
                 href=f"#/p/{project.pid}/automations?item={w['id']}")


def _outcome(row: dict[str, Any], verdict: str) -> dict[str, Any]:
    icon = {"passed": "check-circle", "failed": "x-circle"}.get(verdict, "dashed")
    said = f"Outcome: {verdict}" + (f" ({row['conclusion']})" if row.get("conclusion") else "")
    return _step(icon, said, at=row.get("at"), tone=TONE.get(verdict))


def _reader(project: Any, last: dict[str, Any] | None, key: str | None) -> dict[str, Any]:
    when = f" ({key}) at {last.get('at')}" if last else ""
    return _step("eye", f"What read it: Health's CI check{when}, through the GitHub API or gh",
                 href=f"#/p/{project.pid}/checks")


def _steps(project: Any, row: dict[str, Any], w: dict[str, Any] | None, verdict: str) -> list[dict[str, Any]]:
    """Why, what fired it, where, the outcome, the commit, what read it, its output and the next step."""
    last, key = _read_by(project)
    branch = f" on {row['branch']}" if row.get("branch") else ""
    output = (_step("external", "Output: the log is kept on GitHub (Open the run on GitHub, below)") if row.get("url")
              else _step("dashed", "Output: the log is kept on GitHub; its page was not recorded", tone="nm"))
    return [_why(project, row, w),
            _step("merge", f"What fired it: {str(row.get('event') or 'its trigger').replace('_', ' ')}{branch}"),
            _step("server", f"Where: {(w or {}).get('runner') or 'GitHub'}"), _outcome(row, verdict),
            _step("code", f"Commit: {row.get('commit') or 'not recorded'}"), _reader(project, last, key), output,
            _next(project, verdict, last)]


def trace(factory: Any, run: str) -> dict[str, Any]:
    """One CI run as steps, with its page on GitHub."""
    project, row = find(factory, run)
    verdict = hist.verdict(row)
    w = _workflow(project, row)
    steps = _steps(project, row, w, verdict)
    name = _name(row, w)
    url = row.get("url")
    outcome = hist.OUTCOME[verdict]
    return {"run": run, "kind": "ci", "title": f"CI: {name}", "project": project.pid,
            "project_title": str(project.meta.get("title") or project.pid), "outcome": outcome, "said": verdict,
            "tone": TONE[verdict], "at": row.get("at"), "started": None, "machine": None, "steps": steps,
            "changed": [], "approximate": False, "record": None, "ledger": project.pid, "seq": None,
            "actions": {"item": (w or {}).get("id")}, "url": url}


__all__ = ["find", "trace"]
