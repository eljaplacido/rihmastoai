"""What maintain and evolve means for a project in service (FR-STG8, D-0021): its health, and retiring it.

``maintain_health`` reads, by rule and from the records only, what a person keeping a service running needs:

- **incidents open**: the product's incident cards (a failing production probe opens one, kernel/operate.py) and
  Rihmasto's own incidents about the project (kernel/incidents.py);
- **updates pending**: update cards waiting (a model, a CVE, drift: kernel/observations.py) and model versions
  waiting on a person (kernel/model_versions.py);
- **changes in flight**: change cards open, which go round the change loop (build, gate, delivery);
- **the last release**: its number, its age, and whether its evidence still holds: the newest production probe
  round on it passed (holds), failed (no longer holds), or none ran (not measured, never 0 and never failed);
- **maintenance automations**: the suggestions that keep it in service (probe production, the nightly gate, tell
  me when a check fails, a weekly evaluation) with their state, each set up by a person (kernel/automation_suggest.py);
- **next**: the steps by rule from that state, the most urgent first.

A part that cannot be read says ``not measured`` with why. Reading changes nothing and needs no approval.

``retire`` takes a project out of service: a signed act (a named person, a persona that may, a reason) recorded as
``project_retired`` in its ledger, then archived through kernel/project_archive.py, so it is hidden from the lists,
read-only and restorable, its records kept.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.canon import DecisionRefused
from kernel.maintain_stage import MAINTAIN, MEASURED, due, last_entry, probes, promoted
from kernel.store import Factory, Project

NOT_MEASURED = "not measured"
RETIRERS = ("business_owner", "product_owner", "it", "operations")
KEEPING = ("probe_production", "nightly_gate", "check_failed", "ml_weekly_eval", "weekly_summary")


def _count(read: Any) -> dict[str, Any]:
    """``read()``'s rows as a count, or not measured with why when it cannot be read."""
    try:
        rows = list(read())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"state": NOT_MEASURED, "why": f"{type(exc).__name__}: {str(exc)[:120]}", "count": None, "items": []}
    return {"state": "measured", "count": len(rows), "items": rows[:10]}


def _cards(project: Project, kind: str) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    return [{"id": c["id"], "title": c["title"], "created": c.get("created")}
            for c in Canon(project).cards(state=None, kind=kind) if c["state"] == "open"]


def _heal(factory: Factory, project: Project) -> list[dict[str, Any]]:
    from kernel import incidents

    rows = incidents.incidents(factory, pid=project.pid)
    return [{"id": i["id"], "title": incidents.summary_line(i), "state": i["state"],
             "cause_hypothesis": i.get("cause_hypothesis")} for i in rows if i["state"] not in incidents.DONE]


def _models_waiting(project: Project) -> list[dict[str, Any]]:
    from kernel import model_versions

    return [{"id": f"v{v['version']}", "title": f"model version {v['version']} is a {v['stage']}"}
            for v in model_versions.versions(project) if v["stage"] in ("candidate", "staging")]


def _age_days(factory: Factory, at: Any) -> float | None:
    try:
        when = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((factory.clock.now() - when).total_seconds() / 86400, 1)


def release_state(factory: Factory, project: Project) -> dict[str, Any]:
    """The production release, its age and whether its evidence still holds."""
    rel = promoted(project)
    if rel is None:
        return {"state": NOT_MEASURED, "why": "no release was promoted to production", "release": None}
    at = (rel.get("promoted") or {}).get("at")
    mine = [r for r in probes(project) if r.get("release") == rel["release"]]
    last = mine[-1] if mine else None
    holds = (NOT_MEASURED if last is None or last.get("verdict") == "not measured"
             else "holds" if last.get("verdict") == "passed" else "no longer holds")
    why = ("no production probe has run on it" if last is None
           else f"the newest production probe round ({last.get('at')}) {last.get('verdict')}")
    return {"state": "measured", "release": rel["release"], "promoted_at": at, "age_days": _age_days(factory, at),
            "evidence": holds, "why": why, "probe_at": (last or {}).get("at")}


def _keeping(factory: Factory, project: Project) -> dict[str, Any]:
    from kernel import automation_suggest

    try:
        found = automation_suggest.scan(factory, project.pid)["suggestions"]
    except (OSError, ValueError, KeyError) as exc:
        return {"state": NOT_MEASURED, "why": f"{type(exc).__name__}", "items": []}
    rows = [{"id": s["id"], "label": s["label"], "state": s["state"], "reason": s.get("reason"),
             "action": ((s.get("draft") or {}).get("action") or {}).get("kind")}
            for s in found if s["id"] in KEEPING]
    return {"state": "measured", "items": rows, "offered": sum(1 for r in rows if r["state"] == "offered")}


def _next(health: dict[str, Any]) -> list[dict[str, str]]:
    """The steps by rule from the state, the most urgent first: (step, why, view)."""
    out: list[dict[str, str]] = []
    if health["stage"] == MEASURED and health["due"]:
        out.append({"step": "measure", "why": health["due"], "view": "releases"})
    if health["stage"] == MEASURED and not health["due"]:
        out.append({"step": "move_to_maintain", "why": "its production release passed a probe", "view": "maintain"})
    if health["incidents"].get("count"):
        out.append({"step": "incidents", "why": f"{health['incidents']['count']} incident(s) open",
                    "view": "incidents"})
    if health["release"].get("evidence") == "no longer holds":
        out.append({"step": "incidents", "why": health["release"]["why"], "view": "releases"})
    if health["updates"].get("count"):
        out.append({"step": "updates", "why": f"{health['updates']['count']} update(s) wait on a decision",
                    "view": "inbox"})
    if health["release"].get("evidence") == NOT_MEASURED and health["release"].get("release") is not None:
        out.append({"step": "probe", "why": health["release"]["why"], "view": "releases"})
    if health["automations"].get("offered"):
        out.append({"step": "automations", "why": "maintenance automations are suggested and not set up",
                    "view": "automations"})
    if not out:
        out.append({"step": "change_loop", "why": "nothing waits: a change comes through the change loop",
                    "view": "changes"})
    return out


def _combine(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Combine two ``_count`` results; if either is not measured, the whole is not measured (never 0)."""
    items = [*a["items"], *b["items"]]
    if a["state"] == "measured" and b["state"] == "measured":
        return {"state": "measured", "count": a["count"] + b["count"], "items": items}
    whys = [c["why"] for c in (a, b) if c["state"] != "measured" and c.get("why")]
    return {"state": NOT_MEASURED, "why": "; ".join(whys), "count": None, "items": items}


def maintain_health(factory: Factory, project: Project) -> dict[str, Any]:
    """Stage-8 health of a project, read from its records (see the module's docstring)."""
    stage = project.meta.get("stage", 1)
    incidents = _combine(_count(lambda: _cards(project, "incident")), _count(lambda: _heal(factory, project)))
    updates = _combine(_count(lambda: _cards(project, "update")), _count(lambda: _models_waiting(project)))
    health = {"project": project.pid, "title": project.meta.get("title"), "stage": stage,
              "in_maintain": stage == MAINTAIN, "entered": last_entry(project),
              "due": due(project) if stage == MEASURED else None, "incidents": incidents, "updates": updates,
              "changes": _count(lambda: _cards(project, "change")), "release": release_state(factory, project),
              "automations": _keeping(factory, project), "retirers": list(RETIRERS),
              "intent": project.meta.get("intent"), "scope": "project"}
    health["next"] = _next(health)
    return health


class RetireRefused(DecisionRefused):
    """A retirement the rules refuse: the reason says which."""


def retire(factory: Factory, project: Project, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """Take a project out of service: ``project_retired`` signed, then archived (records kept, restorable)."""
    from kernel import project_archive
    from kernel.access import require
    from kernel.people import is_person

    if not is_person(person):
        raise RetireRefused(f"{person!r} is not a person: a named person retires a project")
    if persona not in RETIRERS:
        raise RetireRefused(f"a {persona} may not retire a project (may: {', '.join(RETIRERS)})")
    why = str(reason or "").strip()[:500]
    if not why:
        raise RetireRefused("say why it is retired: the reason is kept with its records")
    if project.pid.startswith("_") or project.meta.get("archived"):
        raise RetireRefused(f"{project.pid} is not a project in service")
    stage = project.meta.get("stage", 1)
    if stage < MEASURED:
        raise RetireRefused(f"{project.pid} is at stage {stage}, not in service: archive it instead")
    require(project, person, persona)
    rel = promoted(project)
    record = {"project": project.pid, "title": project.meta.get("title"), "stage": stage, "person": person,
              "persona": persona, "reason": why, "release": rel["release"] if rel else None}
    project.log("project_retired", record)
    row = project_archive.archive(factory, project.pid, person=person, persona=persona, reason=f"retired: {why}")
    return {"retired": True, **record, "archived": row}
