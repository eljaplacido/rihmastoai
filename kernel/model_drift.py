"""Model drift comes back as a retrain proposal a person approves (FR-MLO3, D-0020).

``read`` looks at the model version that runs in production (kernel/model_versions.py) by rule:

- its **re-measured evaluations** since it was promoted: the newest one that falls below its threshold (in its
  direction) is drift;
- the **end-user feedback** about the project since then (signals routed to it, kernel/signals.py): as many as
  ``FEEDBACK_REPEATS`` say the same thing again.

``check`` files, when either holds and no retrain proposal is open for that version yet, one **update card** in the
project's Inbox (``payload.kind = "retrain"``): what drifted, the new data to train on (the feedback items and data
newer than the pinned datasets) and the version it would replace. A person decides it (trial, decline, defer);
nothing retrains on its own. With no version in production, or nothing re-measured and no feedback, the answer is
"not measured", never "no drift".
"""

from __future__ import annotations

from typing import Any

from kernel.store import Factory, Project

CHECKERS = ("developer", "ai_architect", "it", "operations", "product_owner", "business_owner")   # who checks drift
FEEDBACK_REPEATS = 3
NOT_MEASURED = "not measured"


def _since(v: dict[str, Any]) -> str:
    moved = [h for h in v.get("history") or [] if h.get("to") == "production"]
    return str(moved[-1]["at"]) if moved else str(v.get("registered_at") or "")


def feedback(factory: Factory, project: Project, since: str) -> list[dict[str, Any]]:
    """End-user feedback routed to the project since ``since``: its id, when and its words (cut)."""
    from kernel import signals

    rows = []
    for s in signals.signals(factory):
        target = s.get("project") or (s.get("routed_to") or {}).get("project")
        if target == project.pid and str(s.get("at") or "") >= since and s.get("state") != "rejected":
            rows.append({"id": s["id"], "at": s.get("at"), "text": str(s.get("text") or "")[:160]})
    return rows


def read(factory: Factory, project: Project) -> dict[str, Any]:
    """Whether the production model drifts, and why, by rule. Reads only."""
    from kernel import model_versions as mv

    prod = mv.in_production(project)
    if prod is None:
        return {"measured": False, "drifting": None, "why": f"{NOT_MEASURED}: no model version runs in production",
                "version": None, "reasons": []}
    since, ev = _since(prod), prod.get("evaluation") or {}
    evals = [e for e in prod.get("evals") or [] if str(e.get("at") or "") >= since]
    heard = feedback(factory, project, since)
    reasons = []
    if evals and mv.meets(ev, float(evals[-1]["value"])) is False:
        reasons.append(f"{ev.get('metric')} fell to {evals[-1]['value']} on {str(evals[-1]['at'])[:10]}, below its "
                       f"threshold {ev.get('threshold')}")
    if len(heard) >= FEEDBACK_REPEATS:
        reasons.append(f"{len(heard)} end-user feedback items about it since it went to production")
    if not evals and not heard:
        return {"measured": False, "drifting": None, "version": prod["version"], "reasons": [],
                "why": f"{NOT_MEASURED}: nothing re-measured and no feedback since version {prod['version']} went to "
                       f"production ({since[:10]})"}
    return {"measured": True, "drifting": bool(reasons), "version": prod["version"], "reasons": reasons,
            "evals": evals[-5:], "feedback": heard[-10:], "since": since,
            "why": "; ".join(reasons) or f"version {prod['version']} holds: {len(evals)} re-measurement(s), "
                                         f"{len(heard)} feedback item(s) since {since[:10]}"}


def open_proposal(project: Project, version: int) -> dict[str, Any] | None:
    from kernel.canon import Canon

    return next((c for c in Canon(project).cards(kind="update") if (c.get("payload") or {}).get("kind") == "retrain"
                 and (c.get("payload") or {}).get("replaces") == version), None)


def check(factory: Factory, project: Project, *, person: str, persona: str) -> dict[str, Any]:
    """Read the drift and, when it drifts, file one retrain proposal a person decides; signed by who asked."""
    from kernel import model_versions as mv
    from kernel.canon import Canon

    mv.signer(project, person, persona, CHECKERS, "checks a model's drift")
    got = read(factory, project)
    card = None
    existing = open_proposal(project, got["version"]) if got.get("drifting") else None
    if got.get("drifting") and existing is None:
        prod = mv.get(project, got["version"])
        new_data = [f"feedback {f['id']}" for f in got["feedback"]] or ["data newer than its pinned datasets"]
        pinned = ", ".join(d["sha256"][:12] for d in prod.get("datasets") or [])
        card = Canon(project).card(
            "update", f"Retrain the model: version {got['version']} drifts",
            body=f"{got['why']}. Train a new version on {', '.join(new_data[:5])} (its datasets were {pinned}) to "
                 f"replace version {got['version']}; register it, and promote it only when its eval gate holds.",
            refs={"model_version": got["version"]},
            payload={"kind": "retrain", "replaces": got["version"], "reasons": got["reasons"], "new_data": new_data,
                     "asked_by": person})
    project.log("model_drift_checked", {"version": got["version"], "drifting": got.get("drifting"),
                                        "measured": got["measured"], "card": card["id"] if card else None,
                                        "person": person, "persona": persona})
    return {**got, "card": card["id"] if card else None, "existing": existing["id"] if existing else None}
