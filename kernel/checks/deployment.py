"""The ``deployment`` check (FR-DPL2): one followed deployment, read: up, which commit or version runs, its last
deploy, its failures and logs, and how far it is from the code line.

It is one Health check per followed deployment (``deployment:<name>``), so the checks' own machinery does the rest:
the schedule, Check now, signed runs, ``check_ran`` with the deployed commit, the incident the ledger sweep opens
for a failure and closes when it passes, Health's list and Explain drawer.

The verdict, by rule (the first that holds):

1. no such followed deployment: not measured (``deploy_not_followed``);
2. the address does not answer as expected: **failed** (``deploy_down``); a name that does not resolve is failed only
   when something else in the same check answered (else this machine is offline: not measured);
3. the latest deploy failed: **failed** (``deploy_failed``), "the previous version still answers" when it does;
4. further behind the code line than allowed (``max_behind`` > 0): **failed** (``deploy_behind``, needs a look);
5. it answers, or the latest deploy succeeded or runs now: **passed**, with the drift said;
6. otherwise **not measured**, with the most specific setup cause: ``deploy_offline_here``,
   ``deploy_private_unreachable``, ``deploy_not_read``. A setup cause opens no incident.

Readers run one after another within a 60 s budget; the readers after the one that gave the deployed commit are read
only while half the budget is left. The summary (it reaches the ledger) is built from parsed fields only: no address,
log line or repository.
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result

BUDGET_S = 60.0
OFFLINE = ("dns", "no_route")


def _age(at: Any, now: dt.datetime) -> str:
    try:
        when = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    hours = (now - when).total_seconds() / 3600
    if hours < 1:
        return "deployed within the hour"
    return f"deployed {int(hours)} h ago" if hours < 48 else f"deployed {int(hours // 24)} days ago"


def _read_all(project: Any, spec: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    from kernel import deploy_readers

    started, readings, skipped, deployed = time.monotonic(), [], [], False
    for reader in spec.get("readers") or []:
        spent = time.monotonic() - started
        if spent > BUDGET_S or (deployed and spent > BUDGET_S / 2):
            skipped.append(str(reader.get("kind")))
            continue
        got = deploy_readers.read(project, reader, spec)
        readings.append(got)
        deployed = deployed or (got["state"] == "read" and bool(got.get("commit") or got.get("version")))
    return readings, skipped


def _reader_said(r: dict[str, Any]) -> str:
    """A reader's reason in fixed words: an SSH command's own output is never said in the summary."""
    if r["kind"] == "ssh":
        from kernel import machine_ssh

        return machine_ssh.words(str(r.get("reach") or "remote_error"))
    return str(r.get("why") or "not read")


def _offline(up: dict[str, Any] | None) -> bool:
    """No answer because this machine could not reach the network (a public address only)."""
    return up is not None and up.get("state") == "not_measured" and up.get("reach") in OFFLINE \
        and not up.get("private")


def _failure(spec: dict[str, Any], up: dict[str, Any] | None, latest: dict[str, Any] | None,
             drift: dict[str, Any], answered: bool) -> str | None:
    """The cause of a failure (rules 2 to 4), or None."""
    if (up or {}).get("state") == "down" or (_offline(up) and answered):
        return "deploy_down"
    if (latest or {}).get("deploy") == "failure":
        return "deploy_failed"
    limit, behind = int(spec.get("max_behind") or 0), drift.get("behind")
    if limit and isinstance(behind, int) and behind > limit:
        return "deploy_behind"
    return None


def _verdict(spec: dict[str, Any], up: dict[str, Any] | None, latest: dict[str, Any] | None,
             drift: dict[str, Any], answered: bool) -> tuple[str, str | None]:
    """(verdict, cause) by the rules of the module's docstring."""
    cause = _failure(spec, up, latest, drift, answered)
    if cause:
        return "failed", cause
    state = (up or {}).get("state")
    if state == "up" or (latest or {}).get("deploy") in ("success", "in_progress"):
        return "passed", None
    if _offline(up):
        return "not measured", "deploy_offline_here"
    if state == "not_measured" and (up or {}).get("private"):
        return "not measured", "deploy_private_unreachable"
    return "not measured", "deploy_not_read"


def _up_said(up: dict[str, Any] | None) -> str | None:
    if up is None:
        return None
    if up["state"] == "up":
        return f"up, {up['status']} in {up['ms']} ms" + (f", TLS {up['tls_days']} days" if up.get("tls_days") else "")
    if up["state"] == "down":
        return f"down: {up.get('why')}"
    return f"not measured: {up.get('why')}"


def _deployed_said(deployed: dict[str, Any], now: dt.datetime) -> str:
    what = str((deployed.get("commit") or "")[:7] or deployed.get("version") or "")
    if deployed.get("commit") and deployed.get("version"):
        what += f" ({deployed['version']})"
    age = _age(deployed["at"], now) if deployed.get("at") else ""
    return f"runs {what}" + (f", {age}" if age else "")


def _latest_said(latest: dict[str, Any] | None, up: dict[str, Any] | None) -> str | None:
    deploy = (latest or {}).get("deploy")
    if deploy == "failure":
        still = "; the previous version still answers" if (up or {}).get("state") == "up" else ""
        return "the latest deploy failed" + still
    return "a deploy is in progress" if deploy == "in_progress" else None


def _summary(spec: dict[str, Any], up: dict[str, Any] | None, deployed: dict[str, Any] | None,
             latest: dict[str, Any] | None, drift: dict[str, Any], readings: list[dict[str, Any]],
             now: dt.datetime) -> str:
    from kernel import deploy_drift

    parts = [_up_said(up), _deployed_said(deployed, now) if deployed else None, _latest_said(latest, up),
             deploy_drift.said(drift).split(":")[0] if deployed else None]
    unread = [f"{r['kind']}: {_reader_said(r)}" for r in readings if r["state"] != "read"]
    if unread and not deployed:
        parts.append("not read (" + "; ".join(unread[:2]) + ")")
    said = "; ".join(p for p in parts if p)
    return f"{spec['name']} ({spec['environment']}): " + (said or "nothing could be read")


def _reading_line(r: dict[str, Any]) -> str:
    if r["state"] != "read":
        return f"{r['kind']}: not read: {r.get('why')}"
    found = [(r.get("commit") or "")[:12], r.get("version") or "",
             f"deploy {r['deploy']}" if r["deploy"] != "unknown" else ""]
    return f"{r['kind']}: " + (", ".join(x for x in found if x) or "read")


def _evidence(up: dict[str, Any] | None, readings: list[dict[str, Any]], failures: list[dict[str, Any]],
              logs: dict[str, Any] | None, skipped: list[str]) -> list[str]:
    lines = [f"address: {_up_said(up)}"] if up else []
    lines += [_reading_line(r) for r in readings]
    lines += [f"failed: {f.get('what')}" + (f" ({f['url']})" if f.get("url") else "") for f in failures]
    if logs:
        lines.append(f"{logs['errors']} error lines in {logs['window']}")
        lines += [f"log: {ln}" for ln in logs.get("lines") or []]
    return lines + [f"{k}: not read in time (the check's 60 s were spent)" for k in skipped]


def _picked(readings: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(the reading that gave the deployed commit or version, the one that says the latest deploy's state)."""
    read = [r for r in readings if r["state"] == "read"]
    deployed = next((r for r in read if r.get("commit") or r.get("version")), None)
    if deployed and deployed.get("deploy") != "unknown":
        return deployed, deployed
    return deployed, next((r for r in read if r.get("deploy") != "unknown"), deployed)


def _draft(spec: dict[str, Any], readings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The ask to the agent where a failing SSH-read deployment runs, else a reader's own (a machine not reached)."""
    from kernel import deploy_events

    failing = next((r for r in readings if r["kind"] == "ssh" and r.get("deploy") == "failure"), None)
    found = deploy_events.draft(spec, failing) if failing else None
    return found or next((r.get("draft") for r in readings if r.get("draft")), None)


def _failures_and_logs(readings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The five newest failed deploys across the readers, and the first log summary."""
    failures = sorted((f for r in readings for f in r.get("failures") or []), key=lambda f: str(f.get("at")),
                      reverse=True)[:5]
    return failures, next((r["logs"] for r in readings if r.get("logs")), None)


def read_one(project: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """Read one followed deployment and judge it (no record kept: ``run`` keeps it through the checks' store)."""
    from kernel import deploy_drift, deploy_follow, deploy_readers

    up = deploy_readers.up(spec) if spec.get("url") else None
    readings, skipped = _read_all(project, spec)
    deployed, latest = _picked(readings)
    drift = deploy_drift.drift(project, spec, deployed)
    failures, logs = _failures_and_logs(readings)
    verdict, cause = _verdict(spec, up, latest, drift, answered=any(r["state"] == "read" for r in readings))
    kept = {k: deployed.get(k) for k in ("kind", "commit", "version", "at", "link")} if deployed else None
    return {"verdict": verdict, "cause": cause, "deployment": spec["name"], "environment": spec["environment"],
            "summary": _summary(spec, up, deployed, latest, drift, readings, project.factory.clock.now()),
            "evidence": _evidence(up, readings, failures, logs, skipped),
            "tier": deploy_follow.tier(project, spec["environment"])["tier"], "up": up, "deployed": kept,
            "deploy": (latest or {}).get("deploy", "unknown"), "failures": failures, "logs": logs, "drift": drift,
            "readers": [{k: r.get(k) for k in ("kind", "state", "why", "reach", "fix")} for r in readings],
            "skipped": skipped, "commit": str((deployed or {}).get("commit") or "")[:12] or None,
            "draft": _draft(spec, readings)}


def run(ctx: Ctx) -> dict[str, Any]:
    from kernel import deploy_events, deploy_follow
    from kernel.checks import store

    name = str(ctx.config.get("deployment") or "")
    spec = deploy_follow.get(ctx.project, name)
    if spec is None:
        return not_measured(f"no followed deployment named {name or '(none)'}: follow it on Destinations",
                            cause="deploy_not_followed", deployment=name or None)
    try:
        out = read_one(ctx.project, spec)
    except Exception as exc:  # noqa: BLE001 - deploy code's own bug: said without its text, which may hold an address
        return not_measured(f"the deployment check itself broke ({type(exc).__name__}); its result is kept so the "
                            "others still run", cause="check_broke", deployment=name)
    key = f"deployment:{name}"
    before = (store.results(ctx.project, key, 1) or [{}])[-1].get("verdict")
    events = deploy_events.observe(ctx.project, spec, out | {"by": {"person": ctx.person, "persona": ctx.persona},
                                                             "via": "check", "at": ctx.project.factory.clock.stamp()},
                                   before)
    verdict = out.pop("verdict")
    summary, evidence = out.pop("summary"), out.pop("evidence")
    if verdict == "not measured":
        return not_measured(summary, evidence, **out, events=events)
    return result(verdict, summary, evidence, **out, events=events)


CHECKS = (Check("deployment", "Deployment", "a followed deployment: up, which commit or version runs, its last "
                "deploy, drift from the code line", run, options=("deployment",), needs=("deployment",),
                every="15m"),)
