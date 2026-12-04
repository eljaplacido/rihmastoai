"""The agent swarm of a project (FR-SWM1): every agent that works on it as a lane, what each is doing, whether it can
hear a nudge, and whether what was sent to it arrived.

The owner (2026-11-30): "just reviewing agents talking through chats is not enough"; nudges never reached the
running session; forty-six sessions of one run showed as one; a hand-off could not be followed. ``view`` answers,
for one project and a time window (24 hours, 7 or 30 days), by reading only:

- **lanes** in four bands, as the chart kit's swim lanes draw them (cockpit/static/timelanes.js): *People* (their
  nudges, hand-offs and questions to agents), *Coding agents* (one lane per Claude Code or Codex session and per
  Cursor workspace, from kernel/agent_sessions.py; a tool installed with no session seen, or a folder on another
  computer, is a lane that says so with its fix), *Rihma's agents* (the assistant, the analyst, the verifier and
  the builder cell, from their runs in the ledger, with what they cost) and *Pipelines* (each automation, the CI
  check, the other checks and releases). Each mark is a record with its id, so a click opens it;
- **reach** per lane (kernel/swarm_reach.py): whether the agent hears a nudge now, at its next session, only when
  it reads the channel, only by copy, or not at all, with the fix;
- the **tracker** (kernel/swarm_tracker.py): every nudge (kernel/nudge.py) and every hand-off, step by step: a
  nudge is sent, delivered (to which session, by which hook) and answered; a hand-off is handed (copied,
  downloaded, launched live in Console, or filed for the builder cell), picked up (running) and answered. The same
  hand-off given several times within ten minutes is one item said "x3". A stalled step says why and its fix;
- **stuck**: the lanes that need a person (a nudge that cannot be heard, a session waiting for an answer, a hand-off
  nobody picked up, a context nearly full, a failing automation or CI run), each with its evidence and fix;
- a **summary** (active now, waiting on you, stuck, open nudges and the oldest one's age, what Rihma's agents cost in
  the window) and **cannot_see**, what Rihmasto could not read and why.

``lane`` is one lane in depth for the drawer: its to-do list, what it is doing now, the files it touched, its
context, its reach and the nudges sent to it. Nothing here writes.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from kernel import agent_channel as ch
from kernel import agent_hook, agent_sessions, nudge, run_events, swarm_reach, swarm_tracker
from kernel.agent_sessions import plural
from kernel.swarm_tracker import handoffs, moment, stuck

WINDOWS = {"24h": 1, "7d": 7, "30d": 30}
BANDS = [{"key": "people", "label": "People"}, {"key": "coding", "label": "Coding agents"},
         {"key": "rihma", "label": "Rihma's agents"}, {"key": "pipelines", "label": "Pipelines and automations"},
         {"key": "cloud", "label": "Cloud and remote agents"}]    # cld: kernel/cloud_review.py
ROLE_WORDS = {"assistant": "Rihma, the assistant", "analyst": "Rihma, the analyst", "verifier": "Rihma, the verifier",
              "builder": "The builder cell"}
OUTCOME_TONE = {"ok": "good", "failed": "critical", "refused": "critical", "escalated": "serious", "look": "warning",
                "not_measured": "nm", "nothing": "neutral", "would": "neutral"}
MAX_SESSION_LANES = 30
RIHMA_KINDS = ("model_run", "cell_ran", "gate", "merged", "escalated")
PIPE_KINDS = ("automation_ran", "check_ran", "release_done", "release_failed", "probe_failed")


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# -- the coding agents ----------------------------------------------------------------------------------------------

def _lane_sub(s: dict[str, Any], away: str | None) -> str:
    return " · ".join(x for x in (s.get("folder"), f"branch {s['branch']}" if s.get("branch") else None,
                                 f"on {away}" if away else None) if x)


def _session_lane(pid: str, s: dict[str, Any], reach: dict[str, Any]) -> dict[str, Any]:
    span_tone = "warning" if s.get("waiting") else "good" if s["active"] else "neutral"
    who = s.get("harness_label") or s["harness"]
    away = s.get("machine") if not s.get("here") else None      # a session on another machine (FR-DEV3)
    sub = _lane_sub(s, away)
    mark = {"id": s["lane"], "kind": "span", "at": s.get("started_at") or s.get("last_active_at"),
            "end": s.get("last_active_at"), "ongoing": bool(s["active"]), "tone": span_tone,
            "label": s.get("title") or s.get("last_prompt") or f"{who} session {str(s['id'])[:8]}"}
    return {"key": s["lane"], "band": "coding", "label": f"{who} {str(s['id'])[:8]}", "sub": sub,
            "icon": "bot", "harness": s["harness"], "session": s["id"], "marks": [mark], "reach": reach,
            "state": _state(s), "title": s.get("title") or s.get("last_prompt"), "now_doing": s.get("now_doing"),
            "context": s.get("context"), "todos_open": sum(1 for t in s.get("todos") or []
                                                          if t.get("status") in ("pending", "in_progress")),
            "matched_by": s.get("matched_by"), "folder": s.get("folder"), "last_active_at": s.get("last_active_at"),
            "started_at": s.get("started_at"), "active": s["active"], "machine": away}


def _state(s: dict[str, Any]) -> str:
    """Waiting on you only when its hook said so (a permission or an idle notice); a tool call that has run for minutes
    is a long step, said as such, never guessed to be a question for you."""
    if s.get("waiting"):
        return "waiting_on_you"
    if s.get("tool_pending") and s["active"]:
        return "long_step"
    return "active" if s["active"] else "idle"


def _ghosts(project: Any, found: dict[str, Any], seen: set[str]) -> list[dict[str, Any]]:
    """A lane for each coding agent installed here with no session seen, and for folders on another computer."""
    rows = []
    here = [f for f in found["folders"] if f["here"]]
    main = here[0] if here else None
    for tool, word, short in (("claude-code", "Claude Code", "claude"), ("cursor", "Cursor", "cursor")):
        if not found["installed"].get(tool) or tool in seen or main is None:
            continue
        reach = swarm_reach.of_folder(project, short, main["path"])
        rows.append({"key": f"{tool}:none", "band": "coding", "label": word, "sub": main["label"], "icon": "bot",
                     "harness": tool, "session": None, "marks": [], "reach": reach, "state": "not_seen",
                     "off": {"note": f"{word} is installed; no session of it seen in {main['path']}"}})
    for f in found["folders"]:
        if not f["here"]:
            note = f"{f['path']} is not on this computer: its agents cannot be seen"
            if f.get("machine"):     # its machine's reading level says how its agents are seen (FR-DEV3)
                note = __import__("kernel.devlive", fromlist=["machine_state"]).machine_state(
                    project.factory, f["machine"])["said"]
            rows.append({"key": f"away:{f['label']}", "band": "coding", "label": f"Agents in {f['label']}",
                         "sub": f["path"], "icon": "server", "harness": None, "session": None, "marks": [],
                         "reach": swarm_reach.of_folder(project, "claude", None), "state": "unreachable",
                         "off": {"note": note}})
    return rows


def _coding(project: Any, since: dt.datetime, found: dict[str, Any]) -> list[dict[str, Any]]:
    presence = agent_hook.read_presence(project)
    conns = swarm_reach.connections(project)
    rows = []
    for s in found["sessions"][:MAX_SESSION_LANES]:
        end = moment(s.get("last_active_at"))
        if not s["active"] and (end is None or end < since):
            continue
        reach = swarm_reach.of_session(project, s, presence=presence, conns=conns)
        if presence.get(str(s["id"]), {}).get("waiting"):
            s = s | {"waiting": True}
        rows.append(_session_lane(project.pid, s, reach))
    return rows


# -- what the ledger and the channel say ----------------------------------------------------------------------------

def _mark(ev: dict[str, Any], kind: str = "tick") -> dict[str, Any]:
    return {"id": ev["id"], "kind": kind, "at": ev.get("started") or ev.get("ended"),
            "end": ev.get("ended") if kind == "span" else None,
            "tone": OUTCOME_TONE.get(str(ev.get("outcome")), "neutral"), "label": str(ev.get("what") or ev["kind"])}


def _rihma_lanes(events: list[dict[str, Any]], costs: dict[str, float]) -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = {}
    for ev in events:
        if ev["kind"] not in RIHMA_KINDS:
            continue
        who = ev.get("who") or {}
        role = str(who.get("role") or "") if ev["kind"] == "model_run" else "builder"
        role = role or "assistant"
        lane = by.setdefault(role, {"key": f"rihma:{role}", "band": "rihma", "label": ROLE_WORDS.get(role, f"Rihma, {role}"),
                                    "icon": "sparkles", "marks": [], "runs": 0, "cost_usd": 0.0})
        lane["marks"].append(_mark(ev))
        lane["runs"] += 1
        lane["cost_usd"] += costs.get(ev["id"], 0.0)
    for lane in by.values():
        lane["tail"] = plural(lane["runs"], "run") + (f", ${lane['cost_usd']:.2f}" if lane["cost_usd"] else "")
    return list(by.values())


def _pipeline_lanes(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = {}
    for ev in events:
        if ev["kind"] not in PIPE_KINDS:
            continue
        refs = ev.get("refs") or {}
        if ev["kind"] == "automation_ran":
            key, label, icon = f"au:{refs.get('automation')}", f"Automation {refs.get('automation') or ''}".strip(), "clock"
        elif ev["kind"] == "check_ran" and str(refs.get("check") or "").split(":")[0] == "ci":
            key, label, icon = "ci", "CI", "pipeline"
        elif ev["kind"] == "check_ran":
            key, label, icon = "checks", "Checks", "pulse"
        else:
            key, label, icon = "release", "Releases", "server"
        lane = by.setdefault(key, {"key": key, "band": "pipelines", "label": label, "icon": icon, "marks": [],
                                   "failed": 0, "look": 0})
        lane["marks"].append(_mark(ev, "dot"))
        lane["failed"] += ev.get("outcome") in ("failed", "refused")     # by Health's cause: a setup gap never fails
        lane["look"] += ev.get("outcome") == "look"
    for lane in by.values():
        lane["tail"] = plural(len(lane["marks"]), "run") + (f", {lane['failed']} failed" if lane["failed"] else "") + (
            f", {lane['look']} to look at" if lane["look"] else "")
    return sorted(by.values(), key=lambda r: r["key"])


def _costs(project: Any, since: str) -> dict[str, float]:
    """What each of Rihma's model runs in the window cost, by its record's id (as kernel/run_events.py names it)."""
    out: dict[str, float] = {}
    for rec in project.ledger().of_kind("model_run"):
        ev = rec.get("event") or {}
        c = (ev.get("payload") or {}).get("cost_usd")
        if str(ev.get("at") or "") >= since and isinstance(c, (int, float)):
            out[f"{project.pid}:L-{rec.get('seq')}"] = float(c)
    return out


def _agent_lane_for(m: dict[str, Any], coding: list[dict[str, Any]]) -> str | None:
    """The session lane an agent's channel post belongs to: the one of its tool whose span holds the post, else the
    newest of its tool."""
    a = m["author"]
    tool = str(a.get("harness") or a.get("name") or "").lower()
    mine = [r for r in coding if r.get("harness") and (r["harness"] == tool or tool.startswith(r["harness"]))
            and r.get("session")]
    at = moment(m["at"])
    for r in mine:
        start, end = moment(r.get("started_at")), moment(r.get("last_active_at"))
        if at and start and end and start <= at <= end + dt.timedelta(minutes=5):
            return r["key"]
    return mine[0]["key"] if mine else None


# -- the view ------------------------------------------------------------------------------------------------------

def _people_lane(tracker: list[dict[str, Any]], since: str) -> dict[str, Any]:
    marks = []
    for t in tracker:
        if str(t["at"]) < since:
            continue
        done = t["state"] == "answered"
        tone = "serious" if t.get("stalled") else "good" if done else "neutral"
        marks.append({"id": t["id"], "kind": "diamond", "at": t["at"], "tone": tone, "hollow": not done,
                      "label": t["title"]})
    return {"key": "people", "band": "people", "label": "People", "icon": "user", "marks": marks,
            "tail": f"{len(marks)} sent"}


def _links(tracker: list[dict[str, Any]], coding: list[dict[str, Any]], since: str) -> list[dict[str, Any]]:
    out = []
    keys = {r.get("session"): r["key"] for r in coding if r.get("session")}
    for t in tracker:
        if t["kind"] != "nudge" or str(t["at"]) < since:
            continue
        d = t["steps"][1]
        sess = next((k for s, k in keys.items() if t.get("delivered_to") and str(s).startswith(t["delivered_to"])),
                    None)
        if d["done"] and sess:
            out.append({"from": {"row": "people", "at": t["at"]}, "to": {"row": sess, "at": d["at"]},
                        "tone": "good" if t["state"] == "answered" else "neutral", "open": t["state"] != "answered"})
    return out


def reach_by_target(project: Any, found: dict[str, Any], coding: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The reach a nudge to a tool, or to one session, has now: the best of that tool's sessions."""
    out: dict[str, dict[str, Any]] = {}
    for r in coding:
        if r.get("harness") and r.get("reach"):
            if r.get("session"):
                out[f"{r['harness']}:{str(r['session'])[:8]}"] = r["reach"]
            if r.get("machine"):     # an ask elsewhere is not a nudge here: never the tool's best (FR-DEV3)
                continue
            prev = out.get(r["harness"])
            out[r["harness"]] = swarm_reach.best([x for x in (prev, r["reach"]) if x]) or r["reach"]
    here = next((f for f in found["folders"] if f["here"]), None)
    for tool, short in (("claude-code", "claude"), ("cursor", "cursor")):
        if tool not in out:
            out[tool] = swarm_reach.of_folder(project, short, here["path"] if here else None)
    return out


def reach_for(project: Any, to: str, session: str | None = None, *, home: Path | None = None) -> dict[str, Any]:
    """Where a nudge to a tool (or one of its sessions) would arrive and when, said for the person before sending."""
    found = agent_sessions.sessions(project, home=home)
    presence, conns = agent_hook.read_presence(project), swarm_reach.connections(project)
    rows = [{"harness": s["harness"], "session": s["id"],
             "reach": swarm_reach.of_session(project, s, presence=presence, conns=conns, home=home)}
            for s in found["sessions"][:MAX_SESSION_LANES]]
    by = reach_by_target(project, found, rows)
    key = f"{to}:{str(session)[:8]}" if session else to
    reach = by.get(key) or by.get(to) or (swarm_reach.best(list(by.values())) if to == nudge.ANY else None) \
        or swarm_reach.of_folder(project, "claude", None)
    word = nudge.TARGETS.get(to, to) + (f" session {str(session)[:8]}" if session else "")
    return reach | {"target": word}


def _work_lanes(project: Any, since: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    """Rihma's lanes and the pipelines' (a band with no work is one lane that says so), and what Rihma cost."""
    events = run_events.events(project, since=since, kinds=RIHMA_KINDS + PIPE_KINDS)
    costs = _costs(project, since)
    rihma = _rihma_lanes(events, costs) or [{
        "key": "rihma:none", "band": "rihma", "label": "Rihma's agents", "icon": "sparkles", "marks": [],
        "off": {"note": "Rihma's agents did no work on this project in this window",
                "ask": "What can Rihma's agents do on this project?"}}]
    pipes = _pipeline_lanes(events) or [{
        "key": "pipes:none", "band": "pipelines", "label": "Automations and CI", "icon": "clock", "marks": [],
        "off": {"note": "No automation, CI or check ran here in this window",
                "ask": "Which automations should run on this project?"}}]
    return rihma, pipes, round(sum(costs.values()), 4)


def _mark_posts(project: Any, coding: list[dict[str, Any]], since: str) -> None:
    """Each agent's channel post in the window as a mark on its session's lane."""
    for m in ch.read(project).get("messages") or []:
        if m["author"]["kind"] == "agent" and str(m["at"]) >= since and (key := _agent_lane_for(m, coding)):
            lane = next(r for r in coding if r["key"] == key)
            lane["marks"].append({"id": m["id"], "kind": "dot", "at": m["at"], "tone": "info",
                                  "label": f"{m['kind']}: {str(m['text'])[:100]}"})


def _summary(found: dict[str, Any], coding: list[dict[str, Any]], items: list[dict[str, Any]],
             stuck_now: list[dict[str, Any]], cost: float) -> dict[str, Any]:
    open_items = [t for t in items if t["kind"] in ("nudge", "question") and t["state"] in ("sent", "delivered")]
    return {"active": sum(1 for r in coding if r.get("active")),
            "waiting_on_you": sum(1 for s in stuck_now if s["rule"] == "waiting_on_you"),
            "stuck": len(stuck_now), "open_nudges": len(open_items),
            "oldest_open_at": min((t["at"] for t in open_items), default=None),
            "sessions_seen": len(found["sessions"]), "sessions_in_window": len(coding), "cost_usd_window": cost,
            "last_session_at": next((s.get("last_active_at") for s in found["sessions"]), None)}


def view(project: Any, window: str = "24h", *, home: Path | None = None, now: str | None = None) -> dict[str, Any]:
    """The swarm of one project over the window: lanes, links, tracker, stuck, summary and what cannot be seen."""
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    now = now or project.factory.clock.stamp()
    since_t = (moment(now) or dt.datetime.now(dt.UTC)) - dt.timedelta(days=WINDOWS[window])
    since = _iso(since_t)
    found = agent_sessions.sessions(project, home=home)
    coding = _coding(project, since_t, found)
    ghosts = _ghosts(project, found, {r["harness"] for r in coding} | {s["harness"] for s in found["sessions"]})
    rihma, pipes, cost = _work_lanes(project, since)
    reach_of = reach_by_target(project, found, coding)
    items = swarm_tracker.tracker(project, reach_of, now)
    _mark_posts(project, coding, since)
    # an archived project is read-only: nothing on it needs a person but restoring it (SW-swarm-1)
    stuck_now = [] if project.meta.get("archived") else swarm_tracker.stuck(coding, items, pipes)
    summary = _summary(found, coding, items, stuck_now, cost)
    out = {"project": project.pid, "window": window, "windows": list(WINDOWS), "now": now, "since": since,
           "bands": BANDS, "lanes": [_people_lane(items, since)] + coding + ghosts + rihma + pipes,
           "links": _links(items, coding, since), "tracker": items, "stuck": stuck_now, "summary": summary,
           "reach": reach_of, "levels": swarm_reach.LEVELS, "folders": found["folders"],
           "installed": found["installed"], "cannot_see": found["cannot_see"],
           "sessions": [_roster(s) for s in found["sessions"][:MAX_SESSION_LANES]],
           "said": said(project, summary, stuck_now)}
    return __import__("kernel.cloud_review", fromlist=["x"]).into_swarm(project, out)   # cld: the cloud band


def _roster(s: dict[str, Any]) -> dict[str, Any]:
    return {k: s.get(k) for k in ("lane", "id", "harness", "harness_label", "title", "last_prompt", "folder",
                                  "matched_by", "started_at", "last_active_at", "active", "branch")}


def said(project: Any, summary: dict[str, Any], stuck_now: list[dict[str, Any]]) -> str:
    """The swarm in one or two sentences, for the view's head and Ask Rihma."""
    title = project.meta.get("title") or project.pid
    if not summary["sessions_seen"]:
        head = f"No coding agent session has been seen on {title}"
    else:
        head = (f"On {title}, {plural(summary['active'], 'agent session')} active now, "
                f"{summary['sessions_in_window']} in this window, {summary['sessions_seen']} seen in all")
    more = []
    if summary["open_nudges"]:
        more.append(f"{plural(summary['open_nudges'], 'nudge')} open")
    if stuck_now:
        more.append(f"{len(stuck_now)} need you: {stuck_now[0]['said']}")
    return head + (": " + "; ".join(more) if more else "") + "."


def lanes_listed(project: Any, *, home: Path | None = None) -> list[dict[str, Any]]:
    """The sessions a lane can be opened for, newest first."""
    return [_roster(s) for s in agent_sessions.sessions(project, home=home)["sessions"][:MAX_SESSION_LANES]]


def lane(project: Any, lane_key: str, *, home: Path | None = None, now: str | None = None) -> dict[str, Any]:
    """One lane in depth (the drawer): the session's own record read again, its reach, nudges and presence."""
    found = agent_sessions.sessions(project, home=home)
    row = next((s for s in found["sessions"] if s["lane"] == lane_key), None)
    if row is None:
        raise KeyError(f"no session {lane_key} on this project (it may have ended more than a while ago)")
    full = agent_sessions.detail(row)
    presence = agent_hook.read_presence(project).get(str(row["id"]))
    reach = swarm_reach.of_session(project, full, presence={str(row["id"]): presence} if presence else {})
    short = str(row["id"])[:8]
    mine = [n for n in nudge.listed(project, now) if n["to"] in (row["harness"], nudge.ANY)
            and (not n.get("session") or n["session"] == short)]
    return {"lane": lane_key, "session": full, "reach": reach, "presence": presence, "nudges": mine,
            "levels": swarm_reach.LEVELS}


__all__ = ["BANDS", "WINDOWS", "handoffs", "lane", "reach_by_target", "said", "stuck", "view"]
