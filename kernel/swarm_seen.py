"""When each agent was last heard, and never hiding one that cannot be heard (FR-SWV1-AC-2, FR-SWV1-AC-7).

- ``heartbeat(lane, presence, now)``: a coding session's last heartbeat from Rihmasto's hook (kernel/agent_hook.py
  presence), ``{heard_at, age_s, said}``: "heard 3 min ago", or "no hook heard: not connected". It is read from the
  presence alone, never guessed from the transcript;
- ``annotate(project, v, ctx)`` (a step of kernel/swarm_plus.py):
  1. each lane of a tool with no session seen gets ``seen {last_seen_at, said}`` from the newest of the tool's
     sessions at any age, its hook presence and its last post in the agent channel; its note says "Not connected,
     last seen 2 days ago" or "Not connected, never seen here". After a Connect (an ``ide_connected`` record for the
     folder) with no presence since, the lane is ``waiting_first``: "Connected at 14:05, waiting for its first
     heartbeat"; the Swarm re-reads every 10 seconds, so it turns to heard;
  2. a tool and folder whose sessions all ended before the window keeps a hatched lane, "Claude Code in shop: last
     seen 3 days ago (session 1a2b3c4d), nothing in this window", with Open session, instead of only a count;
  3. every reach gets ``delivery``: what a nudge to it does now (``delivery_word``).

Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.swarm_tracker import moment

WORDS = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode"}
DELIVERY = {
    "live": "delivers at its next prompt or tool call",
    "next_session": "queued: delivers when it connects (its next session)",
    "on_read": "queued: delivers when it connects (when it reads the channel)",
    "by_ask": "queued: an ask waits for it on its own machine",
    "copy_only": "can't deliver until it is connected: copy it in or Connect it",
    "unreachable": "can't deliver: its folder is not on this computer",
}


def ago(at: Any, now: Any) -> str:
    """How long ago, in words: "3 min ago", "2 h ago", "2 days ago"."""
    a, b = moment(at), moment(now)
    if a is None or b is None:
        return "at an unknown time"
    s = max(0, int((b - a).total_seconds()))
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{round(s / 60)} min ago"
    if s < 48 * 3600:
        return f"{round(s / 3600)} h ago"
    return f"{round(s / 86400)} days ago"


def delivery_word(reach: dict[str, Any] | None) -> str:
    """What a nudge to an agent with this reach does now."""
    return DELIVERY.get(str((reach or {}).get("level") or ""), "delivery unknown: copy it in to be sure")


def heartbeat(lane: dict[str, Any], presence: dict[str, Any] | None, now: str) -> dict[str, Any]:
    """The session's last heartbeat from Rihmasto's hook, or that no hook was heard."""
    heard = (presence or {}).get(str(lane.get("session_id") or lane.get("session") or ""))
    if not heard:
        heard = next((p for sid, p in (presence or {}).items()
                      if lane.get("session") and str(sid).startswith(str(lane["session"])[:8])), None)
    if not heard or not heard.get("at"):
        return {"heard_at": None, "age_s": None, "said": "no hook heard: not connected"}
    a, b = moment(heard["at"]), moment(now)
    age = int((b - a).total_seconds()) if a and b else None
    return {"heard_at": heard["at"], "age_s": age, "event": heard.get("event"),
            "said": f"heard {ago(heard['at'], now)}"}


def _connected_at(project: Any, tool: str) -> str | None:
    """When the tool was last connected on this project (the ledger's ide_connected records)."""
    word = "claude" if tool == "claude-code" else tool
    out = None
    for rec in project.ledger().of_kind("ide_connected"):
        ev = rec.get("event") or {}
        pl = ev.get("payload") or {}
        if str(pl.get("tool") or pl.get("harness") or "claude").startswith(word):
            out = str(ev.get("at") or "") or out
    return out


def _last_post(project: Any, tool: str) -> str | None:
    from kernel import agent_channel as ch

    ats = [str(m["at"]) for m in ch.read(project).get("messages") or []
           if m["author"]["kind"] == "agent" and str(m["author"].get("harness") or m["author"].get("name") or "")
           .lower().startswith(tool.split("-")[0])]
    return max(ats, default=None)


def _seen_of(project: Any, tool: str, found: dict[str, Any], presence: dict[str, Any], now: str) -> dict[str, Any]:
    """When a tool was last seen on this project at all: its newest session, its hook, its last channel post."""
    times = [s.get("last_active_at") for s in found["sessions"] if s.get("harness") == tool]
    times += [p.get("at") for p in presence.values() if p.get("harness") == tool]
    times.append(_last_post(project, tool))
    last = max((str(t) for t in times if t), default=None)
    word = WORDS.get(tool, tool)
    connected = _connected_at(project, tool)
    if connected and not any(str(p.get("at") or "") >= connected for p in presence.values()
                             if p.get("harness") == tool):
        hhmm = connected[11:16] if connected[:10] == str(now)[:10] else connected[:16].replace("T", " ")
        return {"last_seen_at": last, "connected_at": connected, "state": "waiting_first",
                "said": f"Connected at {hhmm}, waiting for its first heartbeat"}
    if last is None:
        return {"last_seen_at": None, "said": "Not connected, never seen here", "word": word}
    return {"last_seen_at": last, "said": f"Not connected, last seen {ago(last, now)}", "word": word}


def _ghost(project: Any, lane: dict[str, Any], found: dict[str, Any], presence: dict[str, Any], now: str) -> None:
    tool = str(lane.get("harness") or "")
    if lane.get("state") == "unreachable" or not tool:
        lane["seen"] = {"last_seen_at": None, "said": (lane.get("off") or {}).get("note") or "out of reach"}
        return
    seen = _seen_of(project, tool, found, presence, now)
    lane["seen"] = seen
    if seen.get("state") == "waiting_first":
        lane["state"] = "waiting_first"
    lane["off"] = dict(lane.get("off") or {}) | {"note": f"{seen['said']} ({lane.get('sub') or 'its folder'})"}


def _older(v: dict[str, Any], found: dict[str, Any], now: str) -> list[dict[str, Any]]:
    """A hatched lane for each tool and folder whose sessions all ended before the window."""
    shown = {(r.get("harness"), r.get("folder")) for r in v["lanes"] if r.get("band") == "coding" and r.get("session")}
    out: dict[tuple[Any, Any], dict[str, Any]] = {}
    for s in found["sessions"]:
        key = (s.get("harness"), s.get("folder"))
        if key in shown or key in out or s.get("machine"):
            continue
        word = s.get("harness_label") or WORDS.get(str(s.get("harness")), s.get("harness"))
        note = (f"{word} in {s.get('folder') or 'its folder'}: last seen {ago(s.get('last_active_at'), now)} "
                f"(session {str(s['id'])[:8]}), nothing in this window")
        reach = (v.get("reach") or {}).get(str(s.get("harness"))) or {}
        out[key] = {"key": f"older:{s['lane']}", "band": "coding", "label": f"{word} (older)", "sub": s.get("folder"),
                    "icon": "bot", "harness": s.get("harness"), "session": None, "newest_lane": s["lane"],
                    "marks": [], "reach": reach, "state": "older",
                    "seen": {"last_seen_at": s.get("last_active_at"),
                             "said": f"last seen {ago(s.get('last_active_at'), now)}"},
                    "off": {"note": note, "open": s["lane"]}}
    return list(out.values())


def annotate(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    """Heartbeats on the session lanes, last seen on the others, older sessions kept, delivery on every reach."""
    from kernel import agent_hook

    presence = agent_hook.read_presence(project)
    found, now = ctx["found"], v["now"]
    for lane in v["lanes"]:
        if lane.get("band") != "coding":
            continue
        if lane.get("session"):
            lane["heartbeat"] = heartbeat(lane, presence, now)
        else:
            _ghost(project, lane, found, presence, now)
    older = _older(v, found, now)
    if older:
        at = max(i for i, r in enumerate(v["lanes"]) if r.get("band") == "coding") + 1 if any(
            r.get("band") == "coding" for r in v["lanes"]) else len(v["lanes"])
        v["lanes"][at:at] = older
    for lane in v["lanes"]:
        if isinstance(lane.get("reach"), dict):
            lane["reach"] = lane["reach"] | {"delivery": delivery_word(lane["reach"])}
    v["reach"] = {k: r | {"delivery": delivery_word(r)} for k, r in (v.get("reach") or {}).items()}


def unreachable(v: dict[str, Any]) -> list[dict[str, Any]]:
    """The coding lanes a nudge cannot reach now (copy only, unreachable, never seen), each with when last seen."""
    out = []
    for r in v["lanes"]:
        if r.get("band") != "coding":
            continue
        level = str((r.get("reach") or {}).get("level") or "")
        if level in ("copy_only", "unreachable") or r.get("state") in ("not_seen", "unreachable", "waiting_first",
                                                                         "older"):
            seen = r.get("seen") or {}
            last = (r.get("heartbeat") or {}).get("said") or seen.get("said") or ""
            out.append({"key": r["key"], "label": r["label"], "level": level, "said": last,
                        "fix": (r.get("reach") or {}).get("fix"), "delivery": delivery_word(r.get("reach"))})
    return out


__all__ = ["DELIVERY", "ago", "annotate", "delivery_word", "heartbeat", "unreachable"]
