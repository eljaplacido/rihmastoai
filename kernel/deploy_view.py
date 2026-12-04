"""Followed deployments in every view (FR-DPL3): Destinations' rows, the panel, across projects, the governance trace.

``rows`` gives one destination per followed deployment (group ``deployed``, kind ``followed``), joined to
``destinations.view()`` (never to ``deployed()``, which stays the paved roads' own, so IT's address checks do not probe
a followed address a second time). Its state comes from the last result of its check: no result is configured, a pass
is healthy, a failure failing, not measured is said so, never "down". Reads only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

STATE = {None: "configured", "passed": "healthy", "failed": "failing", "not measured": "not measured"}
TIER_WORD = {"dev": "development", "test": "test", "prod": "production"}


def _last(project: Any, name: str) -> dict[str, Any] | None:
    from kernel.checks import store

    rows = store.results(project, f"deployment:{name}", 1)
    return rows[-1] if rows else None


def _incident(project: Any, name: str) -> str | None:
    """The open (or investigated) incident of the deployment's check, or None."""
    from kernel import incidents

    try:
        docs = incidents.incidents(project.factory, pid=project.pid)
    except (OSError, ValueError):
        return None
    where = f"check:deployment:{name}"
    hit = next((d for d in docs if d.get("where") == where and d.get("state") in ("open", "investigating")), None)
    return str(hit["id"]) if hit else None


def _what(last: dict[str, Any]) -> str | None:
    dep = last.get("deployed") or {}
    commit, version = (dep.get("commit") or "")[:7], dep.get("version")
    if not commit and not version:
        return None
    return f"{commit} ({version})" if commit and version else commit or version


def _since(project: Any, name: str, dep: dict[str, Any]) -> str | None:
    """When the running commit or version was first seen there (a reader that names no deploy time)."""
    from kernel import deploy_events

    rows = [r for r in deploy_events.seen(project, name) if r.get("commit") == dep.get("commit")
            and r.get("version") == dep.get("version")]
    return rows[-1]["at"] if rows else None


def one(project: Any, spec: dict[str, Any], dest: Callable[..., dict[str, Any]],
        action: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """One followed deployment as a destination row."""
    from kernel import deploy_follow

    last = _last(project, spec["name"]) or {}
    state = STATE.get(last.get("verdict"), "not measured")
    tier = deploy_follow.tier(project, spec["environment"])["tier"]
    incident = _incident(project, spec["name"]) if state == "failing" else None
    label = f"{spec.get('label') or spec['name']} ({spec['environment']}, followed)"
    name = spec["name"]
    row = dest(f"followed:{name}", "deployed", "followed", label, state=state, environment=spec["environment"],
               last=_last_row(project, name, last),
               health={"verdict": last.get("verdict"), "at": last.get("at"), "why": last.get("summary"),
                       "by": f"check deployment:{name}"} if last else None,
               url=spec.get("url"), actions=_actions(project.pid, spec, incident, action),
               details=_details(spec, last, tier, incident))
    row["tier"] = TIER_WORD.get(tier, row["tier"])
    return row


def _actions(pid: str, spec: dict[str, Any], incident: Any, action: Callable[..., dict[str, Any]]
             ) -> list[dict[str, Any]]:
    name = spec["name"]
    actions = [action("open", "Open", href=spec["url"]) if spec.get("url") else None,
               action("deploy_check", "Check now", control="deploy_check", deployment=name),
               action("deploy_changes", "What changed", control="deploy_changes", deployment=name),
               action("investigate", "Investigate", href=f"#/p/{pid}/inbox") if incident else None,
               action("deploy_follow", "Edit", control="deploy_follow", deployment=name),
               action("deploy_unfollow", "Stop following", control="deploy_unfollow", deployment=name)]
    return [a for a in actions if a]


def _last_row(project: Any, name: str, last: dict[str, Any]) -> dict[str, Any] | None:
    """The destination's last deploy: what runs, since when (the reader's time, else when first seen), its commit."""
    if not _what(last):
        return None
    dep = last.get("deployed") or {}
    return {"what": _what(last), "at": dep.get("at") or _since(project, name, dep),
            "revision": (dep.get("commit") or "")[:12] or None}


def _details(spec: dict[str, Any], last: dict[str, Any], tier: str, incident: Any) -> dict[str, Any]:
    readers = spec.get("readers") or []
    return {"followed": True, "tier": tier, "readers": [r["kind"] for r in readers],
            "machine": next((r["machine"] for r in readers if r.get("machine")), None),
            "deployed": last.get("deployed"), "drift": last.get("drift"), "up": last.get("up"),
            "failures": last.get("failures") or [], "logs": last.get("logs"),
            "check": f"deployment:{spec['name']}", "incident": incident, "every": spec.get("every"),
            "draft": last.get("draft"), "cause": last.get("cause"), "private": spec.get("private"),
            "label": spec.get("label") or "", "deploy": last.get("deploy"),
            "fix": next((r.get("fix") for r in last.get("readers") or [] if r.get("fix")), [])}


def rows(project: Any, dest: Callable[..., dict[str, Any]], action: Callable[..., dict[str, Any]]
         ) -> list[dict[str, Any]]:
    """Every followed deployment of the project as a destination row (kernel/destinations.py ``view``)."""
    from kernel import deploy_follow

    return [one(project, spec, dest, action) for spec in deploy_follow.listed(project)]


def _rows(project: Any) -> list[dict[str, Any]]:
    from kernel import destinations

    return rows(project, destinations.dest, destinations.action)


def describe(project: Any) -> dict[str, Any]:
    """The panel: the followed rows with their readings, who may, the readers, the last deploys seen and suggestions
    from the cached discovery (it never runs gh itself)."""
    from kernel import deploy_discover, deploy_events, deploy_follow

    out = deploy_follow.describe(project)
    found = _rows(project)
    return out | {"rows": found, "seen": deploy_events.seen(project, limit=10),
                  "suggest": deploy_discover.cached(project), "line": said(found)}


def said(found: list[dict[str, Any]]) -> str:
    """What is deployed where, in one line."""
    if not found:
        return "Nothing followed yet."
    parts = []
    for d in found:
        details = d.get("details") or {}
        part = f"{d['label']} is {d['state']}"
        if d.get("last_delivery"):
            part += f", runs {d['last_delivery']['what']}"
        drift = details.get("drift") or {}
        if drift.get("state") in ("behind", "ahead", "diverged", "same"):
            from kernel import deploy_drift

            part += f", {deploy_drift.said(drift)}"
        parts.append(part)
    return "; ".join(parts) + "."


def chat_more(row: dict[str, Any]) -> str:
    """For "where is this running?" (kernel/destinations_cli.py): a followed row's deploy age and drift."""
    from kernel import deploy_drift

    details = row.get("details") or {}
    parts = []
    at = (row.get("last_delivery") or {}).get("at")
    if at:
        parts.append(f"deployed {str(at)[:16].replace('T', ' ')}")
    drift = details.get("drift") or {}
    if drift.get("state"):
        parts.append(deploy_drift.said(drift).split(":")[0])
    if not (row.get("health") or {}).get("at"):
        parts.append("not read yet")
    return (", " + ", ".join(parts)) if parts else ""


def across(factory: Any) -> list[dict[str, Any]]:
    """One line per project per followed deployment (Ask Rihma across projects, the MCP tool, the scorecard)."""
    from kernel import deploy_follow

    out = []
    for project in factory.projects():
        if project.meta.get("archived") or not deploy_follow.listed(project):
            continue
        for d in _rows(project):
            out.append({"project": project.pid, "title": project.meta.get("title") or project.pid,
                        "deployment": d["id"].split(":", 1)[1], "environment": d["environment"], "tier": d["tier"],
                        "state": d["state"], "runs": (d.get("last_delivery") or {}).get("what"),
                        "drift": ((d.get("details") or {}).get("drift") or {}).get("state"),
                        "why": (d.get("health") or {}).get("why"), "read": (d.get("health") or {}).get("at"),
                        "href": f"#/p/{project.pid}/destinations"})
    return out


# -- the governance trace (kernel/govern_trace.py) ----------------------------------------------------------------

def running_hop(project: Any, sha: str | None) -> tuple[str, str, Any] | None:
    """The Running hop from followed deployments: (state, words, record), or None to keep the hop's own logic."""
    from kernel import deploy_drift, deploy_follow

    followed = deploy_follow.listed(project)
    if not followed:
        return None
    found = _rows(project)
    failing = [d["environment"] for d in found if d["state"] == "failing"]
    if failing:
        return "failing", f"Failing on {', '.join(failing)} (followed).", {"failing": failing}
    return _fix_hop(found, deploy_drift.placed(project, sha)) if sha else None


def _fix_hop(found: list[dict[str, Any]], where: dict[str, list[dict[str, Any]]]) -> tuple[str, str, Any] | None:
    """Where a fix runs among the followed rows: live, cannot be told (not measured, with why), or not live yet."""
    from kernel import deploy_drift

    live = where["live"]
    if live:
        first = live[0]
        names = ", ".join(f"{x['environment']} ({x['deployment']})" for x in live)
        return "ok", (f"Running in {first['environment']} since {str(first['since'])[:16].replace('T', ' ')} "
                      f"(followed: {names} runs a commit that contains it)."), {"live_in": live}
    if where["unknown"]:                        # not measured is never "not live": say why it cannot be told
        names = "; ".join(f"{x['environment']} ({x['deployment']}): {x['why']}" for x in where["unknown"][:3])
        return "not_measured", f"Whether the fix is live cannot be told here: {names}.", {"unknown": where["unknown"]}
    not_in = {x["deployment"] for x in where["not_in"]}
    runs = [d for d in found if d.get("last_delivery") and d["id"].split(":", 1)[1] in not_in]
    if not runs:
        return None
    d = runs[0]
    drift = (d.get("details") or {}).get("drift") or {}
    return "look", (f"Fixed, not live yet: {d['environment']} runs {d['last_delivery']['what']}, "
                    f"{deploy_drift.said(drift)}."), {"not_live": [x["environment"] for x in runs]}


def target_hop(project: Any) -> tuple[str, dict[str, Any]] | None:
    """The Target hop's words when followed deployments say where it runs, or None."""
    from kernel import deploy_follow

    followed = deploy_follow.listed(project)
    if not followed:
        return None
    named = ", ".join(f"{s['environment']} ({s['name']})" for s in followed[:4])
    return f"Followed where it runs: {named}.", {"followed": [s["name"] for s in followed]}
