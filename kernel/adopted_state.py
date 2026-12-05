"""An adopted project's real state, instead of the factory's eight stages (FR-RPJ1; docs/brownfield.md).

A project the factory builds moves through need, concept, spec, build, validation and run. An adopted one did
not: it arrived built (or as a body of work), and the factory monitors, maintains or improves it. Its page
shows that, from its records: what it is doing (monitoring, maintaining, improving), what was taken (the last
commit, the working copy, a snapshot, documents), its baseline and the command that produced it, what was
left out, its last look upstream and whether its origin elsewhere was read (kernel/adopt_origin.py), its watch
(kernel/adopt_watch.py), its activity by area (kernel/areas.py),
the stated commands it could run as a baseline (kernel/adopt_stated.py) and how it is used today.
"""

from __future__ import annotations

from typing import Any

STATES = {"monitor": "monitoring", "maintain": "maintaining", "improve": "improving"}
USAGE = {"explore": "an experiment", "demo": "a prototype", "pilot": "in use by a few", "production": "in production"}
TOOK = {"commit": "its last commit", "working copy": "its working copy (a snapshot)",
        "snapshot": "a snapshot of the folder", "documents": "its documents, to track and evaluate"}


def _baseline(project: Any) -> dict[str, Any]:
    b = project.read("baseline.json") or {}
    runs = b.get("runs") or []
    command = b.get("command") or (" ".join(runs[0].get("command") or []) if runs else None)
    return {"verdict": b.get("verdict") or "not measured", "reason": b.get("reason"), "command": command,
            "stated": bool(b.get("stated")), "revision": (b.get("revision") or "")[:12],
            "failed": b.get("verdict") == "failed"}


def _tests_said(project: Any, own: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    """The baseline, and its tests in words: its own test roots once they ran, not the root's suite (FR-SRC2)."""
    base = _baseline(project)
    if own:
        base.update(own=own, failed=own["verdict"] == "failed")
        return base, own["line"]
    tried = "tried " if base["verdict"] == "not measured" else ""   # a command that measured nothing (FR-CHN3)
    return base, f"baseline {base['revision'] or '?'}: {base['verdict']}" + (
        f" ({tried}{base['command']})" if base["command"] else "")


def _scanned(project: Any) -> dict[str, Any]:
    """Activity from the latest Scan this project, per folder it read (FR-SWO1): a scanned project is measured."""
    from kernel.project_scan import latest
    from kernel.scan_activity import RECENT

    scan = latest(project) or {}
    roots = [r for r in scan.get("roots") or [] if (r.get("activity") or {}).get("here")]
    if not roots:
        return {"measured": False, "line": "activity not measured yet: Scan this project or assess it to measure it"}
    busy = [r for r in roots if (r["activity"].get("recent") or 0) > 0]
    on = f"by the scan of {str(scan.get('at') or '')[:10]}"    # its days end at the scan, never said as today's
    nr = len(roots)
    line = (f"{on}, active in {len(busy)} of {nr} {'folder' if nr == 1 else 'folders'} in the {RECENT} days before it: "
            + ", ".join(f"{r.get('label')} {r['activity']['recent']} {r['activity'].get('unit', '')}".strip()
                        for r in busy[:3])) if busy else f"{on}, no activity in the {RECENT} days before it"
    return {"measured": True, "line": line, "recent": [r.get("label") for r in busy[:3]], "basis": "scan",
            "at": scan.get("at")}


def _activity(areas: dict[str, Any] | None, project: Any = None) -> dict[str, Any]:
    if not areas or not areas.get("measured"):
        return _scanned(project) if project is not None else {"measured": False, "line": "activity not measured yet"}
    act = areas.get("activity") or {}
    if not act.get("measured"):
        return {"measured": False, "line": str(act.get("basis") or "activity not measured")}
    month = act["windows"].get("30") or []
    commits = max((a["commits"] for a in month), default=0)
    line = (f"active in {len(month)} area(s) over 30 days (up to {commits} commits in one), most recently "
            + ", ".join(act.get("recent", [])[:3])) if month else "no commits in the last 30 days"
    return {"measured": True, "line": line, "recent": act.get("recent", [])[:3]}


def state(project: Any) -> dict[str, Any] | None:
    """The adopted project's state for its page, or None when it was not adopted."""
    from kernel import adopt_origin, adopt_stated, adopt_watch, native_guide
    from kernel.adopt import is_adopted

    if not is_adopted(project):
        return None
    adopted = project.read("adopted.json") or {}
    meta = project.meta
    intent = adopted.get("intent") or meta.get("intent") or "improve"
    base, tests_said = _tests_said(project, native_guide.own_tests(project))
    areas = project.read("areas.json", None)
    took = adopted.get("took") or ("snapshot" if adopted.get("snapshot") else "commit")
    sync = adopted.get("last_sync") or {}
    stage8 = " (stage 8, maintain and evolve)" if meta.get("stage") == 8 else ""   # in service (FR-STG8)
    words = [f"Adopted, {STATES.get(intent, intent)}{stage8}", tests_said]
    if sync.get("at"):
        words.append(f"last look upstream {sync['at'][:10]}: {sync.get('new_commits', 0)} new commit(s)")
    origin = adopt_origin.said(project)      # read from its origin elsewhere, or only from a local copy (and when)
    return {"intent": intent, "state": STATES.get(intent, intent), "took": took, "took_said": TOOK.get(took, took),
            "source": adopted.get("source"), "origin": adopted.get("origin"), "left_out": adopted.get("left_out"),
            "baseline": base, "last_sync": sync or None, "origin_read": origin, "watch": adopt_watch.view(project),
            "activity": _activity(areas, project), "has_areas": bool(areas and areas.get("measured")),
            "usage": {"maturity": meta.get("maturity"), "said": USAGE.get(meta.get("maturity") or "", "not said")},
            "stated": adopt_stated.offers(project), "line": " · ".join(words)}
