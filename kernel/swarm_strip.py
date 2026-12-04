"""The swarm's summary strip (FR-SWV1-AC-1): the figures a person filters the swarm by, each with the rows it counts.

``add(project, v, ctx)`` (a step of kernel/swarm_plus.py) adds to the swarm's summary:

- **offline**: the coding lanes that cannot be heard now: out of reach, no session seen, connected but not heard yet,
  only older sessions, or a session that is not active and was heard from (its hook or its transcript) more than
  ``OFFLINE_MIN`` minutes ago;
- **failures_today**: Rihma's and the pipelines' runs that failed, were refused or escalated since the start of today
  (UTC, by the factory's clock), whatever the window, each with its record. They are read by Health's cause rule: a
  setup gap is not measured, never a failure;
- **cost_today**: what the agents cost today, ``{usd, measured, not_measured, why}``: Rihma's runs from the ledger and
  each coding session from its transcript (kernel/swarm_cost.py); ``cost_today_usd`` is None when any lane that
  worked today is not measured, never a guessed figure.

Every lane gets ``flags``, a subset of active, waiting, stuck, offline and failed, and every Needs you item the flags of
its lane; ``v["filters"]`` counts the lanes per flag. The cockpit's strip (cockpit/static/swarm_strip.js) filters the
lanes, the roster and Needs you by them; Ask Rihma opens ``#/p/<pid>/swarm?filter=offline``. Reading only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.swarm_tracker import moment

OFFLINE_MIN = 30
FLAGS = ("active", "waiting", "stuck", "offline", "failed")
FAILED = ("failed", "refused", "escalated")
OFF_STATES = ("unreachable", "not_seen", "waiting_first", "older")


def today_start(now: str) -> str:
    t = moment(now) or dt.datetime.now(dt.UTC)
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT00:00:00Z")


def _heard(lane: dict[str, Any]) -> str | None:
    beat = (lane.get("heartbeat") or {}).get("heard_at")
    return max((str(x) for x in (beat, lane.get("last_active_at")) if x), default=None)


def offline(lane: dict[str, Any], now: str) -> bool:
    """Whether a coding lane cannot be heard now."""
    if lane.get("band") != "coding" or lane.get("key") == "people":
        return False
    if lane.get("state") in OFF_STATES or (not lane.get("session") and lane.get("off")):
        return True
    if lane.get("active"):
        return False
    heard, at = moment(_heard(lane)), moment(now)
    return heard is None or at is None or (at - heard) > dt.timedelta(minutes=OFFLINE_MIN)


def _event_lane(ev: dict[str, Any]) -> str:
    """The swarm lane key for a run event (mirrors kernel/swarm.py _rihma_lanes / _pipeline_lanes)."""
    from kernel.swarm import RIHMA_KINDS

    kind = str(ev.get("kind") or "")
    if kind in RIHMA_KINDS:
        who = ev.get("who") or {}
        role = str(who.get("role") or "") if kind == "model_run" else "builder"
        return f"rihma:{role or 'assistant'}"
    refs = ev.get("refs") or {}
    if kind == "automation_ran":
        return f"au:{refs.get('automation')}"
    if kind == "check_ran":
        return "ci" if str(refs.get("check") or "").split(":")[0] == "ci" else "checks"
    return "release"


def failures_today(project: Any, now: str) -> list[dict[str, Any]]:
    """The runs that failed, were refused or escalated today, by Health's cause (a setup gap is not one)."""
    from kernel import run_events
    from kernel.swarm import PIPE_KINDS, RIHMA_KINDS

    out = []
    for ev in run_events.events(project, since=today_start(now), kinds=RIHMA_KINDS + PIPE_KINDS):
        if ev.get("outcome") in FAILED:
            out.append({"id": ev["id"], "kind": ev["kind"], "lane": _event_lane(ev),
                        "what": str(ev.get("what") or ev["kind"])[:160],
                        "at": ev.get("started") or ev.get("ended"), "outcome": ev["outcome"],
                        "why": str(ev.get("why") or "")[:200] or None})
    return out


def cost_today(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    """What the agents cost today: Rihma's runs and every coding session that worked today."""
    from kernel import swarm, swarm_cost

    start = today_start(v["now"])
    usd = sum(swarm._costs(project, start).values())
    unmeasured: list[str] = []
    rows = {s["lane"]: s for s in ctx["found"]["sessions"]}
    for lane in v["lanes"]:
        row = rows.get(lane["key"]) if lane.get("band") == "coding" and lane.get("session") else None
        if row is None or str(row.get("last_active_at") or "") < start:
            continue
        got = swarm_cost.session_cost(project, row, start, home=ctx.get("home"))
        if got["measured"]:
            usd += float(got["usd"] or 0)
        else:
            unmeasured.append(f"{lane['label']}: {got['why']}")
    return {"usd": round(usd, 4), "measured": not unmeasured, "not_measured": len(unmeasured),
            "why": unmeasured[0] if unmeasured else None}


def _lane_flags(lane: dict[str, Any], stuck_keys: set[str], stuck_tools: set[str], now: str,
                failed_lanes: set[str], failed_ids: set[str]) -> list[str]:
    flags = []
    if lane.get("active"):
        flags.append("active")
    if lane.get("state") == "waiting_on_you":
        flags.append("waiting")
    if lane.get("key") in stuck_keys or (lane.get("session") and lane.get("harness") in stuck_tools):
        flags.append("stuck")
    if offline(lane, now):
        flags.append("offline")
    if lane.get("key") in failed_lanes or any(m.get("id") in failed_ids for m in lane.get("marks") or []):
        flags.append("failed")
    return flags


def _flag_lanes(v: dict[str, Any], fails: list[dict[str, Any]]) -> None:
    """Every lane's flags; a nudge stuck on a tool flags that tool's newest session only."""
    stuck_keys = {str(s.get("lane")) for s in v["stuck"]}
    tools = {str(s.get("lane")) for s in v["stuck"] if ":" not in str(s.get("lane"))}
    failed_lanes = {str(f.get("lane") or "") for f in fails}
    failed_ids = {str(f.get("id") or "") for f in fails}
    seen_tool: set[str] = set()
    for lane in v["lanes"]:
        tool = str(lane.get("harness"))
        hit = bool(lane.get("session")) and tool in tools and tool not in seen_tool
        if hit:
            seen_tool.add(tool)
        lane["flags"] = _lane_flags(lane, stuck_keys, {tool} if hit else set(), v["now"], failed_lanes, failed_ids)


def _flag_stuck(v: dict[str, Any]) -> None:
    """Every Needs you item carries its lane's flags (never active), and its own rule's."""
    by_key = {lane["key"]: lane for lane in v["lanes"]}
    own = {"waiting_on_you": ["waiting"], "failing": ["failed"]}
    for s in v["stuck"]:
        lane = by_key.get(str(s.get("lane"))) or {}
        s["flags"] = sorted({"stuck", *(f for f in lane.get("flags") or [] if f != "active"),
                             *own.get(str(s.get("rule")), [])})


def add(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    """Offline, failures today, cost today; flags on every lane and Needs you item; the count per flag."""
    fails = failures_today(project, v["now"])
    _flag_lanes(v, fails)
    _flag_stuck(v)
    off = [lane for lane in v["lanes"] if "offline" in lane["flags"]]
    cost = cost_today(project, v, ctx)
    v["summary"].update({"offline": len(off), "failures_today": len(fails), "cost_today": cost,
                         "cost_today_usd": cost["usd"] if cost["measured"] else None})
    v["failures_today"] = fails
    v["filters"] = {f: sum(1 for lane in v["lanes"] if f in lane["flags"]) for f in FLAGS}


__all__ = ["FLAGS", "OFFLINE_MIN", "add", "cost_today", "failures_today", "offline", "today_start"]
