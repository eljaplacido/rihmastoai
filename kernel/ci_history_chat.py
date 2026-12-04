"""Ask Rihma about CI over time (FR-AUM1, kernel/ci_run_history.py): "how has CI done?", "CI history of tests",
"did the ci workflow fail this week?".

By rule, from the runs the CI check kept: each workflow's runs, passed and failed, its failing streak and pass rate,
and the commit of its last failure; then the next step from the records: Health's cause and fix when the CI check
fails now, "turn on Health's CI check" when nothing was read, and when the check has not measured, its own words
(never 0 runs or failed). Take me there opens the project's Automations, where each workflow is a lane of its runs.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

ASKS = re.compile(r"\b(how (has|is|did|have) (the |its |my )?ci\b.{0,20}\b(done|been|going|doing|gone)|"
                  r"ci (run )?history|history of (the |its )?ci|\bci runs\b|did (the |its )?ci\b.{0,30}\bfail|"
                  r"(has|have) (the |its )?ci\b.{0,20}\bfail|is (the |its )?ci (passing|failing|green|red))", re.I)
WEEK = re.compile(r"\b(this|last|past) week\b", re.I)
# CI on one pull request (an agent's, "is CI green on PR 14?") is that output's own: cloud agents answer it (FR-CLD2).
ONE_PR = re.compile(r"\b(?:pr|pull request|merge request)\s*#?\d+|#\d+", re.I)


def _named(items: list[dict[str, Any]], question: str) -> list[dict[str, Any]]:
    low = " " + re.sub(r"[^a-z0-9]+", " ", question.lower()) + " "
    hit = [i for i in items if f" {re.sub(r'[^a-z0-9]+', ' ', str(i['name']).lower()).strip()} " in low
           or f" {str(i['file']).rsplit('.', 1)[0].lower()} " in low]
    return hit or items


def _within(rows: list[dict[str, Any]], since: dt.datetime | None) -> list[dict[str, Any]]:
    from kernel.ci_run_history import _when

    return rows if since is None else [r for r in rows if (_when(r.get("at")) or since) >= since]


def _ci_row(project: Any) -> dict[str, Any] | None:
    """Health's row of the project's CI check (its state, cause and last result), or None when it is off."""
    from kernel import health_causes as hc
    from kernel.checks import store as cstore

    if not any(k.split(":")[0] == "ci" for k in cstore.enabled(project)):
        return None
    return next((r for r in hc.project_rows(project) if r.get("kind") == "ci"), {})


def _next_step(project: Any, kept: bool) -> str:
    """What to do next, from Health's own records."""
    row = _ci_row(project)
    if row is None:
        return "Next: turn on Health's CI check (Health, Enable CI/CD status): it reads the workflows' runs."
    cause = row.get("cause") or {}
    if row.get("state") == "failing":
        return f"Next: Health says {cause.get('title') or 'the CI check fails'}. {cause.get('fix') or ''}".strip()
    if kept:
        return "Next: nothing to fix; each workflow's lane on Automations shows its runs."
    said = str((row.get("last") or {}).get("summary") or "the CI check has not read a run")[:200]
    return f"Not measured yet: {said}. {cause.get('fix') or 'Run the CI check on Health.'}"


def project_said(project: Any, question: str) -> str:
    """One project's CI history in words, and the next step."""
    from kernel import ci_run_history as hist

    since = project.factory.clock.now() - dt.timedelta(days=7) if WEEK.search(question) else None
    kept = bool(hist.load(project))
    parts = []
    for w in _named(hist.workflows(project), question)[:4]:
        got = hist.history(project, {"name": w["name"], "file": w["file"]}, limit=300)
        rows = _within(got["runs"], since)
        if not rows:
            parts.append(f"{w['name']}: no run kept" + (" this week" if since else ""))
            continue
        parts.append(hist._summary(w["name"], rows)["said"].rstrip("."))
    title = project.meta.get("title") or project.pid
    if not parts and kept:
        rows = _within([r | {"verdict": hist.verdict(r)} for r in hist.load(project)], since)
        parts.append(hist._summary("its workflows", rows)["said"].rstrip("."))
    head = f"CI of {title}" + (" this week" if since else "") + ": " + ("; ".join(parts) if parts else
                                                                         "no CI run is kept yet")
    return f"{head}. {_next_step(project, kept)}"


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """CI over time for the project the question is about (or each project with CI); None when not this rule's."""
    q = str(question or "")
    if not ASKS.search(q) or ONE_PR.search(q):
        return None
    from kernel import ci_run_history as hist
    from kernel.checks import store as cstore
    from kernel.data_chat import _here, _out

    here = _here(factory, project, q)
    if here is not None:
        return _out(project_said(here, q), f"#/p/{here.pid}/automations", "automations_open", [], here.pid)
    with_ci = [p for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived")
               and (hist.load(p) or any(k.split(":")[0] == "ci" for k in cstore.enabled(p)))]
    if not with_ci:
        return _out("No project reads its CI yet: turn on Health's CI check on a project with GitHub workflows, and "
                    "each workflow's runs are kept from then on.", "#/automations", "automations_open", [], None)
    text = " ".join(project_said(p, q) for p in with_ci[:4])
    one = with_ci[0].pid if len(with_ci) == 1 else None
    return _out(text, f"#/p/{one}/automations" if one else "#/automations", "automations_open", [], one)


__all__ = ["ASKS", "answer", "project_said"]
