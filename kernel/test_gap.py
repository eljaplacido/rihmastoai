"""The step for a Test suite that cannot run here and that Health has no fix of its own for (FR-NXT1).

A sweep of a real home found tests that "need packages not installed here": Health said so, yet Start here, the
Board and "what next?" had no step for it (only a cause Rihma can fix on a confirmation became one), and "run the
tests" proposed a run that ended not measured again. Rihmasto installs nothing, so the step is the person's: install
the packages in the project's Console, with the lines the project's own CI installs them with when it states them
(kernel/runner_ci.py), then run the tests again. Reading only.
"""

from __future__ import annotations

from typing import Any

# The causes that keep every test from running here, and what a person does about each.
DO = {
    "tests_missing_deps": "Install the packages its tests need",
    "tests_none_found": "Name the command that runs its tests",
    "tests_none_ran": "Check the test command and its folder",
}
SHOWN = 2


def _installs(project: Any) -> list[dict[str, Any]]:
    """The lines the project's own CI installs its packages with, when it states them."""
    from kernel import runner_ci, runner_record

    try:
        repo, rev = runner_record.repository(project)
        return runner_ci.stated(repo, rev, runner_ci.is_install) if repo is not None else []
    except (OSError, ValueError, KeyError):
        return []


def _how(project: Any, cid: str, fix: str) -> str:
    if cid != "tests_missing_deps":
        return fix
    lines = _installs(project)
    if not lines:
        return ("install them in its Console with the command its README or requirements file names (Rihmasto "
                "installs nothing), or run the tests on the machine that has them and import the results")
    said = "; ".join(f"`{x['command']}`" + (f" in {x['cwd']}/" if x.get("cwd") else "") for x in lines[:SHOWN])
    return f"its own CI installs them with {said} ({lines[0]['said']}): run that in its Console, then the tests"


def gap(project: Any) -> dict[str, Any] | None:
    """The Test suite's setup gap no Health fix covers: ``{"check", "cause", "title", "why", "route", "control"}``;
    None when its tests can run, or Health has a fix ready for them (kernel/start_here_facts.py)."""
    from kernel.checks.health import project_health, standing

    try:
        rows = project_health(project)["checks"]
    except (OSError, ValueError, KeyError):
        return None
    row = next((r for r in rows if r.get("kind") == "tests" and standing(r) == "not measured"
                and (r.get("cause") or {}).get("id") in DO), None)
    if row is None:
        return None
    cause = row["cause"]
    console = cause["id"] == "tests_missing_deps"
    return {"check": row["check"], "cause": cause["id"], "title": DO[cause["id"]],
            "why": f"Health says {cause['title'][:1].lower()}{cause['title'][1:]}: no test ran, so a run now ends the "
                   f"same way; {_how(project, cause['id'], cause['fix'])}",
            "route": f"#/p/{project.pid}/" + ("console" if console else f"checks?explain={row['check']}"),
            "control": "console_run" if console else None}


__all__ = ["DO", "gap"]
