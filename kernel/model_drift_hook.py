"""The model drift check in the automations (FR-MLO3 with FR-AUT1), plugged in with two calls:

    kernel/automations_text.py     register(au.ACTIONS, TEMPLATES)      the action and its template
    kernel/automations_actions.py  HANDLERS[ACTION] = run                how the action runs

- the action **model_drift_check** reads whether the production model version drifts (kernel/model_drift.py) and,
  when it does and no retrain proposal is open for that version, files one for a person to decide, signed by the
  automation's owner. Nothing retrains on its own;
- the template **check the model for drift every week** runs it on a project on the scheduler.
"""

from __future__ import annotations

from typing import Any

ACTION = "model_drift_check"
TEMPLATES: list[dict[str, Any]] = [
    {"id": "model_drift_weekly", "label": "Check the model for drift every week", "needs": ["project"],
     "about": "Every week, read the production model version's re-measured evaluations and the end-user feedback "
              "about it; when it drifts, a retrain proposal naming the new data and the version it would replace "
              "waits in the Inbox for a person to decide. Nothing retrains on its own.",
     "draft": {"name": "Model drift, every week", "trigger": {"kind": "schedule", "weekly": "mon 05:00"},
               "action": {"kind": ACTION}, "scope": {"kind": "project", "projects": []}}},
]


def register(actions: dict[str, dict[str, Any]], templates: list[dict[str, Any]]) -> None:
    """Add the action to the allow-list and the template to the builder's starting points (idempotent)."""
    from kernel.model_drift import CHECKERS

    actions.setdefault(ACTION, {"label": "check the production model for drift and propose a retrain",
                                "personas": CHECKERS, "per_project": True})
    known = {t["id"] for t in templates}
    templates.extend(t for t in TEMPLATES if t["id"] not in known)


def run(factory: Any, a: dict[str, Any], f: dict[str, Any], tools: Any) -> dict[str, Any]:
    """The action: the drift check on the firing's project, signed by the automation's owner."""
    from kernel import model_drift

    if not f.get("project"):
        raise ValueError("model_drift_check acts on a project, and the firing names none")
    owner = a["owner"]
    got = model_drift.check(factory, factory.project(f["project"]), person=owner["person"], persona=owner["persona"])
    if not got["measured"]:
        return {"outcome": "nothing", "detail": str(got["why"])[:300]}
    detail = (f"it drifts: retrain proposal {got['card']}" if got.get("card") else
              f"it drifts: retrain proposal {got['existing']} is already open" if got.get("existing") else got["why"])
    return {"outcome": "done", "verdict": "failed" if got["drifting"] else "passed", "detail": str(detail)[:300],
            "refs": {"card": got["card"]} if got.get("card") else {}}

