"""Each CI workflow's own result on the Automations map (FR-AUM1): read from the runs Health's CI check kept.

The CI check (kernel/checks/ci.py) judges the latest finished run of any workflow on the default branch, and keeps
the runs it read with each one's workflow name. A workflow on the map takes only its own runs: its latest finished
run says ok or failing; a workflow with no run among those read says so ("no run read"), never another workflow's
verdict. When the CI check could not read GitHub at all, every workflow is not measured for that same reason. A
workflow in another folder of the project (a part with its own repository) is not what the check read.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

HEALTH = {"passed": "ok", "failed": "failing"}


def _verdict(conclusion: str) -> str:
    from kernel.checks.ci import FAIL, PASS

    return "passed" if conclusion in PASS else "failed" if conclusion in FAIL else "not measured"


def _mine(run: dict[str, Any], w: dict[str, Any]) -> bool:
    """A run of this workflow: by its workflow's name (the file's ``name:``, else its file name) or its file."""
    names = {str(w.get("name") or "").lower(), PurePosixPath(str(w.get("file") or "")).stem.lower()} - {""}
    said = {str(run.get(k) or "").lower() for k in ("workflow", "name")} - {""}
    return bool(names & said) or (bool(run.get("path")) and str(run["path"]) == str(w.get("file")))


def kept_runs(project: Any, key: str) -> list[dict[str, Any]] | None:
    """The runs the CI check's latest result kept, newest first; None when it kept none."""
    from kernel.checks import store as cstore

    last = (cstore.results(project, key, 1) or [{}])[-1]
    runs = last.get("runs")
    return [r for r in runs if isinstance(r, dict)] if isinstance(runs, list) else None


def own(ci_state: dict[str, Any] | None, runs: list[dict[str, Any]] | None, w: dict[str, Any],
        main: bool) -> dict[str, Any]:
    """A workflow's health, last result and why it is unknown, from its own runs."""
    if ci_state is None:
        return {"health": "unknown", "last": None, "why_unknown": "the CI check is off on this project, so no run "
                                                                  "is read"}
    if runs is None or ci_state.get("health") not in ("ok", "failing"):        # nothing read: the check's own reason
        return {"health": ci_state["health"], "last": ci_state.get("last"), "why_unknown": None}
    if not main:
        return {"health": "unknown", "last": None, "why_unknown": "the CI check reads the project's main repository, "
                                                                  "not this folder's"}
    done = [r for r in runs if _mine(r, w) and str(r.get("status") or "").lower() == "completed"]
    if not done:
        return {"health": "unknown", "last": None,
                "why_unknown": f"no run of this workflow among the {len(runs)} latest runs the CI check read"}
    latest = done[0]
    conclusion = str(latest.get("conclusion") or "").lower()
    verdict = _verdict(conclusion)
    return {"health": HEALTH.get(verdict, "not_measured"), "why_unknown": None,
            "last": {"at": latest.get("at"), "verdict": verdict, "url": latest.get("url"),
                     "summary": f"{w.get('name')}: {conclusion or 'no conclusion'} ({latest.get('commit') or '-'})"}}
