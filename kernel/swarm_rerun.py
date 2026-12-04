"""Re-run a pipeline lane's run from the Swarm (FR-SWM2-AC-11).

A mark on a Swarm pipeline lane is a record (kernel/run_events.py: ``automation_ran``, ``check_ran``...). ``target``
reads that record again by its id and says what a re-run would do: run the automation again (``AU-3``), or the check
(``ci:build``) again, with the route the cockpit already has for each, or why not here: a release is re-run from
Releases, a Rihma role is asked again, a coding session is resumed (kernel/agent_hold.py, kernel/session_resume.py).

``rerun`` dispatches to the same kernel paths a click on Automations or Health takes (kernel/automations_run.py
``request_run``, kernel/checks/store.py ``run``), each with its own persona rules, and ledgers ``swarm_rerun`` (the
lane, the record it re-ran, the new record or request, the person and persona). A lane with no record is never
re-run.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

PIPE_KINDS = ("automation_ran", "check_ran", "release_done", "release_failed", "probe_failed")


def _record(project: Any, mark_id: str) -> dict[str, Any] | None:
    from kernel import run_events

    return next((ev for ev in run_events.events(project, kinds=PIPE_KINDS) if ev["id"] == mark_id), None)


def newest(project: Any, lane_key: str, key: str | None = None) -> str | None:
    """The newest record on a pipeline lane (``au:AU-3``, ``ci``, ``checks``), of one check when ``key`` names it."""
    from kernel import run_events

    for ev in reversed(run_events.events(project, kinds=PIPE_KINDS)):
        got = offer(ev)
        if got.get("lane") == lane_key and (key is None or got.get("key") == key):
            return str(ev["id"])
    return None


def offer(ev: dict[str, Any]) -> dict[str, Any]:
    """What a re-run of one pipeline record would do, or why not."""
    refs = ev.get("refs") or {}
    if ev.get("kind") == "automation_ran" and refs.get("automation"):
        aid = str(refs["automation"])
        return {"kind": "automation", "id": aid, "lane": f"au:{aid}", "label": f"Re-run automation {aid}",
                "route": f"/api/automations/{aid}/run"}
    if ev.get("kind") == "check_ran" and refs.get("check"):
        key = str(refs["check"])
        return {"kind": "check", "key": key, "lane": "ci" if key.split(":")[0] == "ci" else "checks",
                "label": f"Run check {key} again", "route": f"/api/projects/{{pid}}/checks/{key}/run"}
    if str(ev.get("kind") or "").startswith("release"):
        return {"lane": "release", "why_not": "a release is re-run from Releases, where its steps are",
                "href": "releases"}
    return {"lane": None, "why_not": "this record names nothing that runs again"}


def target(project: Any, lane_key: str, mark_id: str | None = None) -> dict[str, Any]:
    """What re-running the lane's record would do (the newest one when no mark is named), or why not."""
    lane_key = str(lane_key or "")
    if lane_key == "release":
        return {"lane": "release", "why_not": "a release is re-run from Releases, where its steps are",
                "href": "releases"}
    if lane_key.startswith("rihma:"):
        return {"why_not": "Rihma's agents are asked again, not re-run: ask Rihma the same question again",
                "href": "assistant"}
    if ":" in lane_key and lane_key.split(":")[0] in ("claude-code", "cursor", "codex", "opencode", "agy"):
        return {"why_not": "a coding session is not re-run: resume it (Resume, or Resume headless when it has ended)",
                "href": "swarm"}
    mark = str(mark_id or "") or newest(project, lane_key)
    ev = _record(project, mark) if mark else None
    if ev is None:
        return {"why_not": "no record on this lane to re-run"}
    got = offer(ev)
    if lane_key and got.get("lane") and got["lane"] != lane_key and lane_key != "release":
        return {"why_not": f"{mark} is not a record of the {lane_key} lane"}
    return got | {"of": mark, "outcome": ev.get("outcome"), "at": ev.get("started") or ev.get("ended")}


def rerun(project: Any, lane_key: str, mark_id: str | None = None, *, person: str, persona: str,
          scheduler: Any = None) -> dict[str, Any]:
    """Re-run it through the automation's or the check's own path, signed; refused without a person or a record."""
    from kernel import automations_run
    from kernel.checks import store as cstore

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a named person re-runs a lane")
    t = target(project, lane_key, mark_id)
    if t.get("why_not"):
        raise ValueError(t["why_not"])
    if t["kind"] == "automation":
        req = automations_run.request_run(project.factory, t["id"], person=person, persona=persona,
                                          project=project.pid)
        if scheduler is not None:
            scheduler.wake()
        new, said = f"request at {req['at']}", f"{t['id']} runs again at the scheduler's next tick, on {project.pid}."
    else:
        row = cstore.run(project, t["key"], person=person, persona=persona, via="swarm")
        new = str(row.get("id") or row.get("at") or "ran")
        said = f"{t['key']} ran again: {row.get('outcome') or 'done'}."
    project.log("swarm_rerun", {"lane": t["lane"], "of": t["of"], "new": new, "person": person.strip(),
                                "persona": persona})
    return {"lane": t["lane"], "of": t["of"], "kind": t["kind"], "new": new, "said": said}


__all__ = ["PIPE_KINDS", "newest", "offer", "rerun", "target"]
