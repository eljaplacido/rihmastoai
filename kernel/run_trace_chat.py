"""Ask Rihma traces a CI run, a git hook or a run's output (FR-AUM1-AC-14), by rule and without a model.

- "trace the last CI run of <workflow>": the workflow named among the Automations map's CI items, its newest run in
  the CI run history (kernel/ci_run_history.py), traced by kernel/ci_run_trace.py;
- "trace the pre-commit hook on <project>": the hook named among the map's hook items, traced by kernel/hook_trace.py;
- "show the output of AU-005-3": the run's trace with the last lines of its kept output (kernel/run_output.py).

Each answer gives the outcome, the output's last line and the next step, with Take me there to the run. Reading only.
"""

from __future__ import annotations

import re
from typing import Any

CI_RUN = re.compile(r"\b(?:trace|show|open)\b[^?.!]{0,20}\b(?:last|latest|newest)\s+(?:ci|workflow)\s+run\b", re.I)
HOOK = re.compile(r"\b(?:trace|show|open)\b[^?.!]{0,20}\b(?P<name>pre-commit|commit-msg|prepare-commit-msg|post-commit|"
                  r"pre-push|post-checkout|post-merge|pre-rebase|post-rewrite|pre-merge-commit)\s+hook\b", re.I)
OUTPUT = re.compile(r"\b(?:output|log|printed)\b[^?.!]{0,20}\b(?P<run>AU-\d{3,6}-\d{1,7})\b|"
                    r"\b(?P<run2>AU-\d{3,6}-\d{1,7})\b[^?.!]{0,20}\b(?:output|log|print)", re.I)


def _out(text: str, route: str, pid: str | None) -> dict[str, Any]:
    from kernel.data_chat import _out as out

    return out(text, route, "automations_open", [], pid)


def _said(t: dict[str, Any]) -> str:
    outcome = next((s["text"] for s in t["steps"] if s["text"].startswith("Outcome")), f"Outcome: {t.get('said')}")
    last = ((t.get("output") or {}).get("lines") or [""])[-1]
    nxt = t["steps"][-1]["text"] if t["steps"] else ""
    return (f"{t['title']}, {t['run']}: {outcome}." + (f" Its output ends: {last[:200]}" if last else "")
            + f" Next: {nxt}.")


def _route(t: dict[str, Any]) -> str:
    return f"#/p/{t['project']}/automations?run={t['run']}" if t.get("project") else f"#/automations?run={t['run']}"


def _traced(factory: Any, run: str) -> dict[str, Any]:
    from kernel import automation_trace

    try:
        t = automation_trace.trace(factory, run)
    except KeyError as exc:
        return _out(str(exc.args[0] if exc.args else exc), "#/automations", None)
    return _out(_said(t), _route(t), t.get("project"))


def _items(factory: Any, project: Any, question: str, kind: str) -> list[dict[str, Any]]:
    from kernel import automation_map as amap
    from kernel.data_chat import _here

    here = _here(factory, project, question)
    return [it for it in amap.items(factory, here)["items"] if it["kind"] == kind]


def _ci(factory: Any, project: Any, question: str) -> dict[str, Any]:
    from kernel import ci_run_history as hist
    from kernel.automation_chat import named_item
    from kernel.ci_workflow_runs import _mine

    items = _items(factory, project, question, "ci")
    words = [i for i in items if re.search(rf"\bof\s+(?:the\s+)?{re.escape(i['name'])}\b", question, re.I)]
    it = named_item(items, question) or max(words, key=lambda i: len(i["name"]), default=None) or (
        items[0] if len(items) == 1 else None)       # a short name ("CI") is taken after "of"
    if it is None:
        names = ", ".join(i["name"] for i in items[:6]) or "none here"
        return _out(f"Name the workflow to trace (the CI workflows: {names}).", "#/automations", None)
    p = factory.project(it["projects"][0])
    runs = [r for r in hist.load(p) if _mine(r, {"name": it["name"], "file": it.get("file")})]
    if not runs:
        return _out(f"{it['name']} has no run kept yet: Health's CI check keeps the runs it reads (turn it on, or run "
                    "it now).", f"#/p/{p.pid}/checks", p.pid)
    return _traced(factory, hist._run_id(p.pid, runs[0]))


def _hook(factory: Any, project: Any, question: str, name: str) -> dict[str, Any]:
    hooks = [it for it in _items(factory, project, question, "hook") if it["name"] == name]
    if not hooks:
        return _out(f"No {name} hook is in a folder read on this machine.", "#/automations", None)
    return _traced(factory, hooks[0]["id"])


def answer(factory: Any, question: str, project: Any) -> dict[str, Any] | None:
    q = str(question or "")
    if m := OUTPUT.search(q):
        return _traced(factory, (m.group("run") or m.group("run2")).upper())
    if m := HOOK.search(q):
        return _hook(factory, project, q, m.group("name").lower())
    if CI_RUN.search(q):
        return _ci(factory, project, q)
    return None


__all__ = ["answer"]
