"""Who handed what to whom, and which agents work on which goal (FR-SWV1-AC-3, FR-SWV1-AC-4).

``graph(project, v)`` reads the swarm's own view (kernel/swarm_plus.py: lanes, tracker, links) and the agent channel,
and returns ``{nodes, edges, goals, cannot_see}`` in the knowledge graph kit's model (cockpit/static/graph_draw.js):

- **nodes**: each person who handed or nudged (family asked), each coding session (built), Rihma's roles and the
  builder cell (built), the tool a hand-off went to when no session took it (gap), and each goal or change worked on
  (decided). Each has ``id, kind, family, short, label, state, col`` (``col`` places it left to right: people, goals,
  sessions, Rihma's cells);
- **edges**, each with the record it rests on: person to session (a hand-off or a nudge, its state handed, picked up
  or answered; ``ended`` once answered), session to session (an agent's channel post that answers another session's
  message or names its hand-off), person to the builder cell (a hand-off filed for a run), goal to session (works on).
  The stalled ones are listed first;
- **goals**: ``[{id, title, lanes, open_items, state}]``. A session's goal is the item code its branch names
  (kernel/work_structures.py ``CODE``), else the change of the hand-off it took, else the task or card a nudge it got
  named. A session with none is under "no goal said", never guessed.

``add_goals`` (a step of kernel/swarm_plus.py) puts ``goal`` on each coding lane and ``v["goals"]``. Reading only.
"""

from __future__ import annotations

from typing import Any

NONE = "none"
NONE_TITLE = "No goal said"
COL = {"person": 0, "goal": 1, "session": 2, "tool": 2, "role": 3}
FAMILY = {"person": "asked", "goal": "decided", "session": "built", "role": "built", "tool": "gap"}


def _code(text: Any) -> str | None:
    from kernel.work_structures import CODE

    m = CODE.search(str(text or ""))
    return m.group(1) if m else None


def _took(lane: dict[str, Any], tracker: list[dict[str, Any]]) -> str | None:
    """The change of the hand-off this session took."""
    for t in tracker:
        if t.get("kind") == "handoff" and t.get("change") and (t.get("taker") or {}).get("lane") == lane["key"]:
            return str(t["change"])
    return None


def _nudged(lane: dict[str, Any], tracker: list[dict[str, Any]], refs_of: dict[str, dict[str, Any]]) -> str | None:
    """The first task or card a nudge delivered to this session named."""
    sess = str(lane.get("session") or "")
    for t in tracker:
        if t.get("kind") != "nudge" or not t.get("delivered_to") or not sess.startswith(str(t["delivered_to"])):
            continue
        refs = refs_of.get(str(t["id"])) or {}
        named = [*(refs.get("tasks") or []), *(refs.get("cards") or [])]
        if named:
            return str(named[0])
    return None


def _goal_of(lane: dict[str, Any], tracker: list[dict[str, Any]], refs_of: dict[str, dict[str, Any]]) -> str | None:
    """The goal a session works on, from what is recorded only: its branch, the hand-off it took, a nudge's refs."""
    return _code(lane.get("branch")) or _took(lane, tracker) or _nudged(lane, tracker, refs_of)


def _state(keys: list[str], v: dict[str, Any]) -> str:
    stuck = {str(s.get("lane")) for s in v.get("stuck") or []}
    lanes = {r["key"]: r for r in v["lanes"]}
    if any(k in stuck for k in keys):
        return "stuck"
    return "active" if any((lanes.get(k) or {}).get("active") for k in keys) else "idle"


def goals_of(project: Any, v: dict[str, Any]) -> list[dict[str, Any]]:
    """Each goal with the session lanes on it (the lanes get ``goal``); lanes with none under "no goal said"."""
    from kernel import nudge

    rows = {s["lane"]: s for s in (v.get("_found") or {}).get("sessions") or []}
    refs_of = {str(n.get("id")): n.get("refs") or {} for n in nudge.read(project).get("nudges") or []}
    by: dict[str, list[str]] = {}
    for lane in v["lanes"]:
        if lane.get("band") != "coding" or not lane.get("session"):
            continue
        branch = (rows.get(lane["key"]) or {}).get("branch")
        g = _goal_of(lane | {"branch": branch or lane.get("branch")}, v["tracker"], refs_of)
        lane["goal"] = g
        by.setdefault(g or NONE, []).append(lane["key"])
    return [{"id": g, "title": NONE_TITLE if g == NONE else g, "lanes": keys,
             "open_items": _open_items(g, v["tracker"], refs_of), "state": _state(keys, v)}
            for g, keys in sorted(by.items(), key=lambda kv: (kv[0] == NONE, kv[0]))]


def _open_items(goal: str, tracker: list[dict[str, Any]], refs_of: dict[str, dict[str, Any]]) -> int:
    """The tracker items on a goal not answered yet (none for 'no goal said')."""
    if goal == NONE:
        return 0
    return sum(1 for t in tracker if t.get("state") != "answered" and (
        t.get("change") == goal or goal in (refs_of.get(str(t["id"])) or {}).get("tasks", [])))


def add_goals(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    v["_found"] = ctx["found"]
    try:
        v["goals"] = goals_of(project, v)
    finally:
        v.pop("_found", None)


# -- the graph -----------------------------------------------------------------------------------------------------

def _node(nid: str, kind: str, short: str, label: str, state: str = "") -> dict[str, Any]:
    return {"id": nid, "kind": kind, "family": FAMILY[kind], "short": short[:40], "label": label[:200],
            "state": state, "col": COL[kind]}


def _edge_state(t: dict[str, Any]) -> str:
    if t.get("state") == "answered":
        return "answered"
    if t.get("stalled"):
        return "stalled"
    running: dict[str, Any] = next((s for s in t.get("steps") or [] if s.get("key") in ("running", "delivered")), {})
    return "picked up" if running.get("done") else "handed"


def _session_of(t: dict[str, Any], keys: dict[str, str]) -> str | None:
    if t.get("kind") == "handoff":
        return (t.get("taker") or {}).get("lane")
    sid = str(t.get("delivered_to") or "")
    return next((k for s, k in keys.items() if sid and s.startswith(sid)), None)


def _tracker_edges(v: dict[str, Any], nodes: dict[str, dict[str, Any]], keys: dict[str, str]) -> list[dict]:
    out = []
    for t in v["tracker"]:
        if t.get("kind") not in ("handoff", "nudge"):
            continue
        who = str(t.get("by") or (t.get("nudge") or {}).get("by") or "someone")
        pid_ = f"person:{who}"
        nodes.setdefault(pid_, _node(pid_, "person", who, f"{who}, a person who handed or nudged"))
        if t.get("via") == "run":
            target = "rihma:builder"
            nodes.setdefault(target, _node(target, "role", "The builder cell", "Rihma's builder cell"))
        else:
            target = _session_of(t, keys) or f"tool:{t.get('to') or 'coding-agent'}"
            if target.startswith("tool:"):
                nodes.setdefault(target, _node(target, "tool", f"{t.get('to') or 'any agent'}",
                                               "no session took it yet", "unreached"))
        state = _edge_state(t)
        out.append({"from": pid_, "to": target, "kind": t["kind"], "record": t["id"], "state": state,
                    "ended": state == "answered", "stalled": state == "stalled", "title": t.get("title")})
    return out


def _agent_posts(project: Any, since: str) -> list[dict[str, Any]]:
    from kernel import agent_channel as ch

    return [m for m in ch.read(project).get("messages") or [] if m["author"]["kind"] == "agent"
            and str(m["at"]) >= since]


def _post_edges(project: Any, v: dict[str, Any], coding: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Session to session: an agent's post that answers another session's message or names its hand-off."""
    from kernel.swarm import _agent_lane_for

    msgs = _agent_posts(project, str(v["since"]))
    owner = {m["id"]: _agent_lane_for(m, coding) for m in msgs}
    owner |= {t["id"]: (t.get("taker") or {}).get("lane") for t in v["tracker"]
              if t.get("kind") == "handoff" and t["id"] not in owner}
    out = []
    for m in msgs:
        mine, theirs = owner.get(m["id"]), owner.get((m.get("refs") or {}).get("message"))
        if mine and theirs and mine != theirs:
            out.append({"from": mine, "to": theirs, "kind": "post", "record": m["id"], "state": "answered",
                        "ended": True, "stalled": False, "title": str(m.get("text") or "")[:100]})
    return out


def graph(project: Any, v: dict[str, Any]) -> dict[str, Any]:
    """The hand-off graph of the swarm's window."""
    coding = [r for r in v["lanes"] if r.get("band") == "coding" and r.get("session")]
    nodes: dict[str, dict[str, Any]] = {}
    for r in coding:
        nodes[r["key"]] = _node(r["key"], "session", r["label"], r.get("title") or r["label"], r.get("state") or "")
    keys = {str(r["session"]): r["key"] for r in coding}
    edges = _tracker_edges(v, nodes, keys) + _post_edges(project, v, coding)
    goals = v.get("goals") or []
    for g in goals:
        if g["id"] == NONE:
            continue
        gid = f"goal:{g['id']}"
        nodes[gid] = _node(gid, "goal", g["id"], f"{g['title']}: {len(g['lanes'])} session(s)", g["state"])
        edges += [{"from": gid, "to": k, "kind": "works_on", "record": None, "state": "works on", "ended": False,
                   "stalled": False, "title": None} for k in g["lanes"]]
    edges.sort(key=lambda e: (not e["stalled"], e["ended"]))
    return {"project": project.pid, "window": v["window"], "nodes": list(nodes.values()), "edges": edges,
            "goals": goals, "cannot_see": v.get("cannot_see") or [], "said": said(edges)}


def said(edges: list[dict[str, Any]]) -> str:
    hand = [e for e in edges if e["kind"] in ("handoff", "nudge", "post")]
    if not hand:
        return "Nothing was handed or sent to an agent in this window."
    stalled = sum(1 for e in hand if e["stalled"])
    return (f"{len(hand)} hand-off(s), nudge(s) and agent replies in this window"
            + (f"; {stalled} stalled" if stalled else "") + ".")


__all__ = ["NONE", "add_goals", "goals_of", "graph", "said"]
