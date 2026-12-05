"""What a followed deployment's reading brings back (FR-DPL2): a new deploy seen, failing, recovered.

- **A new deploy seen**: the deployed commit (or version) differs from the last one seen for that name. It is kept in
  ``ops/deployments_seen.jsonl`` (trimmed to its last 1000 lines past 1200) and recorded as ``deployment_seen``. The
  first reading after following (or after its address or readers changed) sets the baseline, recorded with
  ``first: true``.
- **Became failing**: ``destination_failing`` (the kind the Review, the automations and their scores already read)
  and a post in the agent channel's ``deployments`` thread, so a coding agent on the project sees it.
- **Recovered**: ``destination_recovered``.

The incident itself is not opened here: the ledger sweep opens it from the check's ``check_ran`` record and closes it
when a later run passes (kernel/heal_wiring.py, kernel/check_incidents.py), so one incident per deployment and one
closing rule. Nothing here keeps an address, a path, a log line or a repository.
"""

from __future__ import annotations

import json
from typing import Any

FILE = ("ops", "deployments_seen.jsonl")
KEEP, TRIM_AT = 1000, 1200
SEEN = "deployment_seen"


def _path(project: Any) -> Any:
    return project.path(*FILE)


def _rows(project: Any) -> list[dict[str, Any]]:
    path = _path(project)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def _append(project: Any, row: dict[str, Any]) -> None:
    path = _path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    rows = _rows(project)
    if len(rows) > TRIM_AT:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[-KEEP:])


def reset(project: Any, name: str) -> None:
    """The address or readers changed: the next reading sets a new baseline, not a new deploy."""
    _append(project, {"at": project.factory.clock.stamp(), "deployment": name, "reset": True})


def seen(project: Any, name: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """The deploys seen, newest last (a reset is left out)."""
    rows = [r for r in _rows(project) if not r.get("reset") and (name is None or r.get("deployment") == name)]
    return rows[-limit:]


def _last(project: Any, name: str) -> dict[str, Any] | None:
    rows = [r for r in _rows(project) if r.get("deployment") == name]
    return rows[-1] if rows else None


def _who(row: dict[str, Any]) -> dict[str, Any]:
    by = row.get("by") or {}
    return {"person": by.get("person"), "persona": by.get("persona"), "via": row.get("via")}


def _seen(project: Any, spec: dict[str, Any], row: dict[str, Any]) -> dict[str, Any] | None:
    """A new deploy, or the baseline, when the reading found a commit or version."""
    from kernel.deploy_readers import _commit

    deployed = row.get("deployed") or {}
    commit, version = _commit(deployed.get("commit")), deployed.get("version")   # only a hash is kept as a commit
    if not commit and not version:
        return None
    last = _last(project, spec["name"])
    if last and not last.get("reset") and last.get("commit") == commit and last.get("version") == version:
        return None
    first = last is None or bool(last.get("reset"))
    drift = row.get("drift") or {}
    kept = {"at": row.get("at") or project.factory.clock.stamp(), "deployment": spec["name"],
            "environment": spec["environment"], "tier": row.get("tier"), "commit": commit, "version": version,
            "deployed_at": deployed.get("at"), "reader": deployed.get("kind")}
    _append(project, kept)
    project.log(SEEN, {"deployment": spec["name"], "environment": spec["environment"], "tier": row.get("tier"),
                       "commit": (commit or "")[:12] or None, "version": version, "deployed_at": deployed.get("at"),
                       "reader": deployed.get("kind"), "behind": drift.get("behind"), "ahead": drift.get("ahead"),
                       "first": first, **_who(row)})
    return kept | {"first": first}


def _channel(project: Any, text: str) -> str | None:
    from kernel import agent_channel

    try:
        return str(agent_channel.post(project, author=agent_channel.SYSTEM, kind="check_result", text=text,
                                      thread="deployments")["id"])
    except (agent_channel.ChannelRefused, OSError, ValueError, KeyError):
        return None


def observe(project: Any, spec: dict[str, Any], row: dict[str, Any], before: str | None) -> dict[str, Any]:
    """Record what this reading brings back; ``before`` is the previous run's verdict."""
    out: dict[str, Any] = {"seen": _seen(project, spec, row)}
    dest = f"followed:{spec['name']}"
    label = spec.get("label") or spec["name"]
    if row.get("verdict") == "failed" and before != "failed":
        text = f"The followed deployment {label} ({spec['environment']}) is failing: {row.get('summary')}"
        mid = _channel(project, text[:600])
        project.log("destination_failing", {"destination": dest, "label": label, "group": "deployed",
                                            "environment": spec["environment"], "why": str(row.get("summary"))[:300],
                                            "check": f"deployment:{spec['name']}", "message": mid, **_who(row)})
        out["became"] = "failing"
    elif before == "failed" and row.get("verdict") != "failed":
        project.log("destination_recovered", {"destination": dest, "label": label,
                                              "environment": spec["environment"], "state": row.get("verdict"),
                                              **_who(row)})
        out["became"] = row.get("verdict")
    return out


def draft(spec: dict[str, Any], reading: dict[str, Any]) -> dict[str, Any] | None:
    """For a failing deployment read over SSH on a machine with an agent: the ask to that agent, sent only on the
    person's Confirm (``ask_put``). The words name the reader and counts, never a log line."""
    detail = reading.get("detail") or {}
    agents = detail.get("agents") or []
    if reading.get("kind") != "ssh" or reading.get("deploy") != "failure" or not agents:
        return None
    reader: dict[str, Any] = next((r for r in spec.get("readers") or [] if r.get("kind") == "ssh"), {})
    what = {"docker": "container", "systemd": "unit"}.get(str(reader.get("template")), "deployment")
    target = reader.get("container") or reader.get("unit") or spec["name"]
    errors = (reading.get("logs") or {}).get("errors")
    count = f" ({errors} error lines in 24 h)" if errors is not None else ""
    return {"to": agents[0], "machine": detail.get("machine"),
            "text": f"Rihmasto reads {what} {target} on {detail.get('machine')} as {detail.get('state')}{count}. "
                    "Please read its logs there and reply with the cause.",
            "why": f"the followed deployment {spec['name']} ({spec['environment']}) is failing",
            "expects": "the cause, and what you changed or suggest", "source": {"deployment": spec["name"]}}
