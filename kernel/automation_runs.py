"""Runs over time, and one run traced (FR-AUM1, FB-0014): what ran when, what was expected and did not come, and
for any run how, why and where it worked and what it changed.

``runs`` reads the runs of the last days from the ledgers, in the one shape every timeline reads
(kernel/run_events.py, F6): each automation's runs (``automation_ran``: its run id, outcome and verdict, the
machine, the ledger range it wrote) and each scheduled check's (``check_ran``). For a project, one lane per
automation and per enabled check; across projects, one lane per project with the worst outcome of each run. A
schedule adds its **expected slots**: an automation's from its own schedule (kernel/automations_run.py
``next_slot``), a check's from its ``every``; a slot with no run before the next one is **missed**, so a schedule
that stopped shows as gaps, never as quiet. Each lane says its cadence in words ("every 1d: 4 runs, 4 failed, 1
missed") and its next run; an automation waiting for its first new commit says so instead of "never ran". Each CI
workflow is a lane of its own runs too (kernel/ci_run_history.py), so a project's lanes count its CI runs.

The window runs ``NEXT_H`` hours past now (``until``), so each lane's next planned run shows ahead of the now rule:
an active scheduled automation's next slot, a scheduled check's last run plus its ``every`` (now when it is due).
A paused automation, one that waits for new commits and a check run by hand have none; a next run past the window
is said in the lane's tail ("; next Mon 07:00 UTC"); a project's lane takes the earliest of its lanes.

``trace`` follows one run, by its run id (``AU-003-12``) or its record (``<project>:L-<seq>``), as steps: why it
exists (who set it up, from which suggestion or watch), what fired it (the schedule, the new commits from one head
to the next, the record it reacted to, or Run now and who asked), its guard and limits, whose rights it acted
with, where it ran and what it read, its outcome and verdict (a "done" whose tests never ran is flagged), the
records it wrote (each linked to the ledger), who was told, and the next step by rule (Health's cause and fix for
a check or a test run). A run recorded before run ids has no written range: the records stamped while it ran are
shown and marked approximate. Reading only.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel import automations as au
from kernel import run_events
from kernel.automations_run import _stamp
from kernel.checks.store import _parse as _when  # an ISO time, or None when it is not one

DAYS = 14
NEXT_H = 24                 # hours past now the timeline shows, for the next planned runs
MAX_SLOTS = 120
RUN_ID = re.compile(r"(AU-\d{3,6})-(\d{1,7})\Z")
RECORD_ID = re.compile(r"(_factory|[a-z0-9][a-z0-9-]{0,80}):L-(\d{1,9})\Z")
TONE = {"ok": "good", "failed": "critical", "refused": "warning", "look": "warning", "not_measured": "nm",
        "nothing": "neutral", "would": "info", "escalated": "warning"}
WORSE = ("failed", "refused", "look", "not_measured", "escalated", "would", "nothing", "ok")
# How a tally says an outcome: a check run whose values need a person's look never "failed" (SW-automations-1)
WORDS = {"look": "need a look", "not_measured": "not measured"}
SAID = {"look": "needs a look"}                     # one run's outcome in words
FAILED = ("failed", "refused", "escalated")         # a run the Failed filter lists
APPROX_S = 120
GRACE_S = 2 * 3600          # a run due less than this long ago may still be on its way


def _mark(ev: dict[str, Any]) -> dict[str, Any]:
    out = ev.get("outcome") or "nothing"
    refs = ev.get("refs") or {}
    run = refs.get("run") if isinstance(refs.get("run"), str) else None
    return {"id": run or ev["id"], "run": run or ev["id"], "at": ev.get("started") or ev.get("ended"),
            "end": ev.get("ended"), "tone": TONE.get(out, "neutral"), "outcome": out, "label": ev.get("what") or "",
            "said": SAID.get(out, out.replace("_", " ")), "failed": out in FAILED,  # the Failed filter's, a look never
            "project": ev.get("project") or ev.get("ledger"), "machine": ev.get("machine"), "seq": ev.get("seq"),
            "item": refs.get("automation") or (f"Check {refs['check']}" if refs.get("check") else None)}


# -- expected slots ------------------------------------------------------------------------------------------------

def _missed(slots: list[dt.datetime], times: list[dt.datetime], until: dt.datetime) -> list[dict[str, Any]]:
    """Each slot, missed when no run came between it and the next slot; the last one only once its grace passed
    (a run due now is not missed yet)."""
    out = []
    for n, slot in enumerate(slots):
        last = n + 1 == len(slots)
        nxt = until if last else slots[n + 1]
        came = any(slot - dt.timedelta(minutes=5) <= t < nxt for t in times)
        due = not last or until - slot >= dt.timedelta(seconds=GRACE_S)
        out.append({"at": _stamp(slot), "missed": not came and due})
    return out


def schedule_slots(trigger: dict[str, Any], since: dt.datetime, now: dt.datetime,
                   times: list[dt.datetime]) -> list[dict[str, Any]]:
    """An automation's schedule over the window: when it was due, and whether a run came."""
    from kernel.automations_run import next_slot

    if trigger.get("kind") != "schedule" or (trigger.get("every") and au.minutes_of(trigger["every"]) < 360):
        return []
    slots: list[dt.datetime] = []
    at = since
    while len(slots) < MAX_SLOTS:
        at = next_slot(trigger, at)
        if at > now:
            break
        slots.append(at)
    return _missed(slots, times, now)


def check_slots(every: str | None, since: dt.datetime, now: dt.datetime,
                times: list[dt.datetime]) -> list[dict[str, Any]]:
    """A check's schedule over the window, counted from its first run there (a check's ``every`` has no clock time)."""
    from kernel.checks import store as cstore

    minutes = cstore.minutes(every) if every else None
    if not minutes or minutes < 360 or not times:
        return []
    step = dt.timedelta(minutes=minutes)
    at = min(times)
    slots: list[dt.datetime] = []
    while at <= now and len(slots) < MAX_SLOTS:
        if at >= since:
            slots.append(at)
        at += step
    return _missed(slots, times, now)


def cadence(word: str, marks: list[dict[str, Any]], slots: list[dict[str, Any]]) -> str:
    """A lane's cadence in words: "every 1d: 4 runs, 4 failed, 1 missed"."""
    failed = sum(1 for m in marks if m["outcome"] in ("failed", "refused"))
    look = sum(1 for m in marks if m["outcome"] == "look")
    nm = sum(1 for m in marks if m["outcome"] == "not_measured")
    missed = sum(1 for s in slots if s.get("missed"))
    parts = [f"{len(marks)} run{'s' if len(marks) != 1 else ''}"]
    parts += [f"{failed} failed"] if failed else []
    parts += [f"{look} need a look"] if look else []
    parts += [f"{nm} not measured"] if nm else []
    parts += [f"{missed} missed"] if missed else []
    return f"{word}: " + ", ".join(parts)


# -- lanes ---------------------------------------------------------------------------------------------------------

def _events(project: Any, since: str) -> list[dict[str, Any]]:
    try:
        return run_events.events(project, since=since, kinds=("automation_ran", "check_ran"))
    except (OSError, ValueError):
        return []


def _times(marks: list[dict[str, Any]]) -> list[dt.datetime]:
    return [t for m in marks if (t := _when(m["at"])) is not None]


def _automation_lane(factory: Any, a: dict[str, Any], evs: list[dict[str, Any]], since: dt.datetime,
                     now: dt.datetime, pid: str) -> dict[str, Any]:
    from kernel import automation_map as amap
    from kernel import automations_run as arun
    from kernel import automations_text as words

    marks = [_mark(e) for e in evs
             if e["kind"] == "automation_ran" and (e.get("refs") or {}).get("automation") == a["id"]]
    set_at = _when(a.get("at")) if a.get("at") else None        # never a missed slot from before it was set
    slots = schedule_slots(a["trigger"], max(since, set_at) if set_at else since, now, _times(marks))
    s = arun.state_of(factory, a["id"])
    when = words.when(a["trigger"])
    nxt = s.get("next_at") if a.get("state", "active") == "active" and a["trigger"]["kind"] == "schedule" else None
    waiting = None
    if not marks:
        waiting = (f"waiting: it runs on the next new commit ({when})" if a["trigger"]["kind"] == "repo" else
                   f"first run {s.get('next_at') or 'when its trigger fires'}")
    return {"key": f"{a['id']}@{pid}", "label": f"{a['id']} {a['name']}", "kind": "automation", "item": a["id"],
            "project": pid, "icon": "clock", "marks": marks, "slots": slots, "next_at": nxt,
            "health": amap.automation_health(a, s.get("last")), "waiting": waiting,
            "tail": cadence(when, marks, slots) + ("; next: on the next new commit"
                                                   if a["trigger"]["kind"] == "repo" and marks else ""),
            "href": "#/automations?item=" + a["id"]}


def _check_next(project: Any, key: str, every: str | None, marks: list[dict[str, Any]],
                now: dt.datetime) -> str | None:
    """A scheduled check's next run: its last run plus its ``every``, now when that is past; None by hand."""
    from kernel.automation_map import _next_check
    from kernel.checks import store as cstore

    if not every:
        return None
    if marks:
        last: dict[str, Any] | None = {"at": marks[-1]["at"]}
    else:
        ran = cstore.results(project, key, 1)
        last = ran[-1] if ran else None
    try:
        got = _next_check(last, every)
    except ValueError:
        return None
    if got is None or got == "due now" or (_when(got) or now) < now:
        return _stamp(now)
    return got


def _check_lane(project: Any, key: str, entry: dict[str, Any], evs: list[dict[str, Any]], since: dt.datetime,
                now: dt.datetime) -> dict[str, Any]:
    marks = [_mark(e) for e in evs if e["kind"] == "check_ran" and (e.get("refs") or {}).get("check") == key]
    every = entry.get("every")
    slots = check_slots(every, since, now, _times(marks))
    return {"key": f"{project.pid}:{key}", "label": f"Check: {key}", "kind": "check", "item": key,
            "project": project.pid, "icon": "pulse", "marks": marks, "slots": slots,
            "next_at": _check_next(project, key, every, marks, now),
            "waiting": None if marks else ("not run in this window" if every else "runs only when a person runs it"),
            "tail": cadence(f"every {every}" if every else "by hand", marks, slots),
            "href": f"#/p/{project.pid}/checks"}


def project_lanes(factory: Any, project: Any, since: dt.datetime, now: dt.datetime) -> list[dict[str, Any]]:
    """One lane per automation reaching the project and per check enabled on it."""
    from kernel.checks import store as cstore

    evs = _events(project, _stamp(since))
    lanes = [_automation_lane(factory, a, evs, since, now, project.pid) for a in au.automations(factory)
             if au.in_scope(project, a["scope"])]
    lanes += [_check_lane(project, key, entry, evs, since, now)
              for key, entry in sorted(cstore.enabled(project).items())]
    from kernel import ci_run_history

    lanes += ci_run_history.lanes(project, since, now)       # each CI workflow's own runs (FR-AUM1)
    return lanes


def _worst(outcomes: list[str]) -> str:
    return min(outcomes, key=lambda o: WORSE.index(o) if o in WORSE else len(WORSE), default="nothing")


def soonest(lanes: list[dict[str, Any]]) -> str | None:
    """The soonest next planned run of the lanes, or None."""
    return min((str(lane["next_at"]) for lane in lanes if lane.get("next_at")), default=None)


def _ahead(lanes: list[dict[str, Any]], now: dt.datetime, until: dt.datetime) -> None:
    """Each lane's missed slots counted, and a next run past the window said in its tail."""
    for lane in lanes:
        lane.setdefault("missed", sum(1 for s in lane["slots"] if s.get("missed")))
        nxt = _when(lane["next_at"]) if lane.get("next_at") else None
        if nxt is not None and nxt > until:
            lane["tail"] = f"{lane['tail']}; next {next_words(nxt, now)}"


def factory_lanes(factory: Any, since: dt.datetime, now: dt.datetime) -> list[dict[str, Any]]:
    """One lane per project: every run of its automations and checks, with its lanes' cadence summed up."""
    out = []
    for p in factory.projects():
        if p.pid.startswith("_"):
            continue
        lanes = project_lanes(factory, p, since, now)
        marks = sorted((m for lane in lanes for m in lane["marks"]), key=lambda m: str(m["at"]))
        missed = sum(1 for lane in lanes for s in lane["slots"] if s.get("missed"))
        failed = sum(1 for m in marks if m["outcome"] in ("failed", "refused"))
        out.append({"key": p.pid, "label": p.meta.get("title") or p.pid, "kind": "project", "project": p.pid,
                    "icon": "folder", "marks": marks, "slots": [], "lanes": len(lanes), "missed": missed,
                    "next_at": soonest(lanes),
                    "worst": _worst([m["outcome"] for m in marks]),
                    "tail": f"{len(lanes)} lane{'s' * (len(lanes) != 1)}: {len(marks)} runs"
                    + (f", {failed} failed" if failed else "")
                    + (f", {missed} missed" if missed else ""), "href": f"#/p/{p.pid}/automations"})
    return out


def runs(factory: Any, project: Any = None, *, days: int = DAYS) -> dict[str, Any]:
    """The run timeline: lanes over the last ``days``, the window and what it says in one line."""
    now = factory.clock.now()
    since = now - dt.timedelta(days=max(1, min(int(days), 60)))
    lanes = project_lanes(factory, project, since, now) if project is not None else factory_lanes(factory, since, now)
    until = now + dt.timedelta(hours=NEXT_H)
    _ahead(lanes, now, until)
    marks = [m for lane in lanes for m in lane["marks"]]
    missed = sum(lane["missed"] for lane in lanes)
    tally = {o: sum(1 for m in marks if m["outcome"] == o) for o in TONE if any(m["outcome"] == o for m in marks)}
    return {"project": project.pid if project is not None else None, "from": _stamp(since), "to": _stamp(now),
            "until": _stamp(until), "now": _stamp(now), "days": days, "lanes": lanes, "tally": tally, "missed": missed,
            "said": _said(len(marks), len(lanes), tally, missed, days)}


def next_words(at: dt.datetime, now: dt.datetime) -> str:
    """When a next run is, in words: "in 40 min", "in 5 h", else "Mon 07:00 UTC"."""
    ahead = (at - now).total_seconds()
    if ahead <= 60:
        return "now"
    if ahead < 3600:
        return f"in {round(ahead / 60)} min"
    if ahead < NEXT_H * 3600:
        return f"in {round(ahead / 3600)} h"
    return at.strftime("%a %H:%M UTC")


def upcoming(lanes: list[dict[str, Any]], now: dt.datetime, n: int = 3) -> list[dict[str, Any]]:
    """The next planned runs of the lanes, soonest first: {lane, label, at, said, href}."""
    rows = [(when, lane) for lane in lanes if lane.get("next_at") and (when := _when(lane["next_at"])) is not None]
    rows.sort(key=lambda r: r[0])
    return [{"lane": lane["key"], "label": lane["label"], "at": lane["next_at"], "said": next_words(when, now),
             "href": lane.get("href")} for when, lane in rows[:n]]


def _said(runs: int, lanes: int, tally: dict[str, int], missed: int, days: int) -> str:
    if not runs:
        return f"No run in the last {days} days." + (" Each lane says what it waits for." if lanes else "")
    return (f"{runs} runs in the last {days} days across {lanes} lane(s)"
            + "".join(f", {n} {WORDS.get(o, o)}" for o, n in tally.items() if o != "ok")
            + (f", {missed} expected run(s) missed" if missed else "") + ".")


__all__ = ["DAYS", "NEXT_H", "cadence", "check_slots", "factory_lanes", "next_words", "project_lanes", "runs",
           "schedule_slots", "upcoming"]
