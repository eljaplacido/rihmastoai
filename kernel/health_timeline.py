"""Health over the last 30 days (FR-HLT2): each day's checks by realness, what moved them, and the target met.

A project's Health tab drew each check's last 30 results, not 30 days, and nothing said how Health changed over a
month. ``series(project, days=30)`` reads, and only reads:

- the runs: each check's kept results (``checks/results.json``) and, for runs older than the first result kept, the
  ledger's ``check_ran`` records, both inside the window;
- each run's state from its cause (kernel/health_causes.py): a real failure is ``real``, a value to look at ``look``,
  a setup gap ``not_measured``, a pass or judged noise ``passed``; a setup gap or judged noise is never a failure and
  never zero. A record with no cause is classified as Health classifies it;
- the days: from the first day with a run, each check's last state on a day carried forward until its next run, so a
  day counts every check that had run by then (``{day, passed, real, look, not_measured, checks: {key: state}}``);
- the events that moved it: a check enabled or disabled, a secret marked, a path left out of the scan, a rotation
  started, an incident opened, resolved or closed, and a checks batch (``{day, at, kind, said, ref}``);
- ``target``: the kinds suggested for the project's type (kernel/checks/recommend.py) enabled and ok now, of all;
- ``empty``: with fewer than two runs, what a person reads instead of a chart: the run so far and when the next
  scheduled run is.

``factory_series(factory, days)`` gives each project's real problems per day, for the sparkline on its Health map row.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

MAX_DAYS = 90
EVENTS = {"check_enabled": "turned on", "check_disabled": "turned off", "assessment_secret_marked": "secret marked",
          "check_folder_excluded": "folder left out", "check_folder_included": "folder read again",
          "secret_scan_excluded": "path left out", "secret_scan_exclusion_revoked": "path read again",
          "secret_rotation_started": "rotation started", "incident_opened": "incident opened",
          "incident_resolved": "incident resolved", "incident_closed": "incident closed",
          "checks_batch_ran": "checks run again"}
STATE = {"real": "real", "look": "look", "setup": "not_measured", "noise": "passed"}


def _when(stamp: Any) -> dt.datetime | None:
    try:
        at = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=dt.UTC)


def _now(project: Any, now: Any) -> dt.datetime:
    got = _when(now) if now is not None else _when(project.factory.clock.stamp())
    return got or dt.datetime.now(dt.UTC)


def state_of(project: Any, row: dict[str, Any]) -> str:
    """passed, real, look or not_measured, from the run's cause (never failed for a setup gap or judged noise)."""
    from kernel import health_causes

    verdict = str(row.get("verdict") or "")
    try:
        cause = health_causes.of(row.get("cause")) or health_causes.of(health_causes.classify(project, row))
    except (AttributeError, LookupError, OSError, TypeError, ValueError):
        cause = None
    if cause is not None:
        return STATE[cause.realness]
    if verdict == "passed":
        return "passed"
    return "real" if verdict == "failed" else "not_measured"


def _kept(project: Any, since: dt.datetime) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The kept results in the window, and when each check's first kept result ran."""
    kept = project.read("checks/results.json", {}) or {}
    rows: list[dict[str, Any]] = []
    first: dict[str, str] = {}
    for key, results in kept.items():
        good = [r for r in results or [] if isinstance(r, dict)]
        rows += [{**r, "check": key} for r in good if (_when(r.get("at")) or since) >= since]
        stamps = [str(r["at"]) for r in good if r.get("at")]
        if stamps:
            first[key] = min(stamps)
    return rows, first


def _runs(project: Any, since: dt.datetime) -> list[dict[str, Any]]:
    """Every run in the window, oldest first: the kept results, then the ledger's for what they no longer keep."""
    rows, first = _kept(project, since)
    for rec in project.ledger().of_kind("check_ran"):
        ev = rec.get("event") or {}
        pl, at = ev.get("payload") or {}, str(ev.get("at") or "")
        key = str(pl.get("check") or "")
        when = _when(at)
        if key and when is not None and when >= since and (key not in first or at < first[key]):
            rows.append({**pl, "at": at, "check": key, "seq": rec.get("seq")})
    return sorted(rows, key=lambda r: str(r.get("at")))


def _days(project: Any, runs: list[dict[str, Any]], end: dt.date) -> list[dict[str, Any]]:
    if not runs:
        return []
    by_day: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        by_day.setdefault(str(r["at"])[:10], []).append(r)
    day = dt.date.fromisoformat(min(by_day))
    now: dict[str, str] = {}
    out = []
    while day <= end:
        for r in by_day.get(day.isoformat(), []):
            now[r["check"]] = state_of(project, r)
        counts = {s: sum(1 for v in now.values() if v == s) for s in ("passed", "real", "look", "not_measured")}
        out.append({"day": day.isoformat(), **counts, "checks": dict(now),
                    "ran": len(by_day.get(day.isoformat(), []))})
        day += dt.timedelta(days=1)
    return out


def _said(kind: str, pl: dict[str, Any]) -> str:
    what = next((pl[k] for k in ("check", "file", "path", "id", "card", "batch") if pl.get(k)), "")
    who = f" by {pl['person']}" if pl.get("person") else ""
    return EVENTS[kind] + (f": {what}" if what else "") + who


def _event(rec: dict[str, Any], since: dt.datetime, ledger: str | None = None) -> dict[str, Any] | None:
    ev = rec.get("event") or {}
    at = str(ev.get("at") or "")
    when = _when(at)
    if when is None or when < since:
        return None
    kind = str(ev.get("kind") or "")
    row = {"day": at[:10], "at": at, "kind": kind, "said": _said(kind, ev.get("payload") or {}),
           "ref": f"L-{rec.get('seq')}"}
    return row | {"ledger": ledger} if ledger else row


def events(project: Any, since: dt.datetime) -> list[dict[str, Any]]:
    from kernel.learn import factory_project

    out = [row for rec in project.ledger().of_kind(*EVENTS) if (row := _event(rec, since)) is not None]
    home = factory_project(project.factory)
    if home.pid != project.pid:
        for rec in home.ledger().of_kind("checks_batch_ran"):
            pl = (rec.get("event") or {}).get("payload") or {}
            if project.pid in (pl.get("projects") or []) and (row := _event(rec, since, home.pid)) is not None:
                out.append(row)
    return sorted(out, key=lambda r: str(r.get("at") or ""))


def target(project: Any) -> dict[str, Any]:
    """The kinds suggested for the project's type that are enabled and ok now, of all of them."""
    from kernel import health_causes
    from kernel.checks import store as cstore
    from kernel.checks.recommend import for_project

    on = cstore.enabled(project)
    kinds = for_project(project, on)["kinds"]
    ok = {r["kind"] for r in health_causes.project_rows(project) if r["state"] == "ok"}
    return {"met": sum(1 for k in kinds if k in ok), "of": len(kinds), "kinds": kinds,
            "ok": [k for k in kinds if k in ok]}


def next_run(project: Any) -> str | None:
    """When the soonest scheduled check runs next, or None when every check runs on demand."""
    from kernel.checks import store as cstore

    soonest = None
    for key, entry in cstore.enabled(project).items():
        every = cstore.minutes(entry.get("every")) if entry.get("every") and not entry.get("paused") else None
        if every is None:
            continue
        last = _when((cstore.results(project, key, 1) or [{}])[-1].get("at"))
        due = (last + dt.timedelta(minutes=every)) if last else _now(project, None)
        soonest = due if soonest is None or due < soonest else soonest
    return soonest.strftime("%Y-%m-%dT%H:%MZ") if soonest else None


def _empty(runs: list[dict[str, Any]], nxt: str | None, days: int) -> str | None:
    if len(runs) >= 2:
        return None
    when = f"next scheduled run {nxt}" if nxt else "no check is scheduled: each runs when a person runs it"
    if not runs:
        return f"No check ran in the last {days} days. The trend draws from the second run; {when}."
    return f"One run so far ({str(runs[0]['at'])[:10]}). The trend draws from the second run; {when}."


def series(project: Any, days: int = 30, now: Any = None) -> dict[str, Any]:
    """The project's Health per day over ``days`` (1 to 90), with its events, target and empty state."""
    days = max(1, min(MAX_DAYS, int(days)))
    end = _now(project, now)
    since = end - dt.timedelta(days=days)
    runs = _runs(project, since)
    rows = _days(project, runs, end.date())
    t, nxt = target(project), next_run(project)
    real_now = rows[-1]["real"] if rows else 0
    said = (f"{len(runs)} run(s) in {days} days; {real_now} real failure(s) now; the target met: {t['met']} of "
            f"{t['of']}")
    return {"project": project.pid, "days": rows, "events": events(project, since), "target": t, "runs": len(runs),
            "window": days, "next_run": nxt, "said": said, "empty": _empty(runs, nxt, days)}


def factory_series(factory: Any, days: int = 30, now: Any = None) -> dict[str, Any]:
    """Each project's real problems (and values to look at) per day, for the Health map's sparklines."""
    out = []
    for project in factory.projects():
        if project.pid.startswith("_") or project.meta.get("archived"):
            continue
        s = series(project, days, now)
        out.append({"project": project.pid, "title": project.meta.get("title") or project.pid,
                    "days": [{"day": d["day"], "real": d["real"], "look": d["look"]} for d in s["days"]],
                    "runs": s["runs"], "real_now": s["days"][-1]["real"] if s["days"] else 0})
    return {"projects": out, "window": max(1, min(MAX_DAYS, int(days)))}


__all__ = ["EVENTS", "MAX_DAYS", "events", "factory_series", "next_run", "series", "state_of", "target"]
