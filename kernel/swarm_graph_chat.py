"""Ask Rihma who handed what to whom, which agents are on a goal, and who hands off to whom (FR-SWV1-AC-3,
FR-SWV1-AC-4, FR-VIZ1-AC-3), by rule from kernel/swarm_graph.py.

- "who handed what to whom?", "show the hand-off graph": each hand-off, nudge and agent reply of the last 30 days
  as from, to, its record and its state, the stalled first; a stalled hand-off nobody picked up gets Send it live
  proposed. Take me there opens the Swarm's graph (``?view=graph``, control swarm_graph);
- "which agents are on goal T-3?", "which agents work on change C-12?", "group the swarm by goal": the goal's
  sessions with their state and open items (``?group=goal``, control swarm_group_goal);
- "who hands off to whom?": the counts per person and agent, the busiest first (the Swarm's layered flow, control
  swarm_flow); "what triggers what?" opens the Automations' flow (control automations_flow).
"""

from __future__ import annotations

import re
from typing import Any

GRAPH = re.compile(r"\bwho (?:handed|gave|sent) what to whom\b|\b(?:show|open|draw)(?: me)? the hand-?off graph\b|"
                   r"\bhand-?off graph\b", re.I)
FLOW = re.compile(r"\bwho (?:hands?|passes) (?:off |work )?to whom\b|\bwho hands off to who\b", re.I)
GOAL = re.compile(r"\bwhich (?:agents?|sessions?) (?:are |is )?(?:on|working on|work on) (?:the )?"
                  r"(?:goal |change |task |card )?(?P<goal>[A-Z][A-Z0-9]{0,9}-\d{1,5})\b|"
                  r"\bgroup (?:the )?(?:swarm|agents|lanes|sessions) by goal\b", re.I)
TRIGGERS = re.compile(r"\bwhat (?:triggers|feeds|starts) what\b", re.I)


def _more() -> Any:
    from kernel import swarm_more_chat

    return swarm_more_chat


def _graph(project: Any) -> dict[str, Any]:
    from kernel import swarm_graph

    return swarm_graph.graph(project, _more()._view(project, "30d"))


def _send_live(factory: Any, project: Any, persona: str, record: str) -> list[dict[str, Any]]:
    """Send it live, proposed for a stalled hand-off whose fix is to send it live."""
    from kernel import swarm_chat

    t = next((x for x in _more()._view(project, "30d")["tracker"] if x["id"] == record), None)
    if t is None or ((t.get("stalled") or {}).get("fix") or {}).get("kind") != "send_live":
        return []
    return swarm_chat._send_live(factory, project, persona, t)


def handed(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    g = _graph(project)
    names = {n["id"]: n["short"] for n in g["nodes"]}
    rows = [e for e in g["edges"] if e["kind"] != "works_on"]
    lines = [g["said"]] + [f"- {names.get(e['from'], e['from'])} to {names.get(e['to'], e['to'])}: {e['kind']} "
                           f"{e['record']}, {e['state']}" for e in rows[:10]]
    if len(rows) > 10:
        lines.append(f"And {len(rows) - 10} more on the graph.")
    stalled = next((e for e in rows if e["stalled"] and e["kind"] == "handoff"), None)
    props = _send_live(factory, project, persona, stalled["record"]) if stalled else []
    if props and stalled:
        lines.append(f"{stalled['record']} is stalled: send it live so the running session reads it. Confirm "
                     "below, signed.")
    return _more().out("\n".join(lines), _more().here(project, "view=graph"), props, "swarm_graph")


def on_goal(project: Any, goal: str | None) -> dict[str, Any]:
    from kernel import swarm_graph

    v = _more()._view(project, "30d")
    goals = v.get("goals") or []
    lanes = {r["key"]: r for r in v["lanes"]}
    pick = [g for g in goals if not goal or g["id"].upper() == goal.upper()]
    if goal and not pick:
        return _more().out(f"No coding agent session works on {goal} in the last 30 days: no branch, hand-off or nudge "
                           "names it.", _more().here(project, "group=goal"), [], "swarm_group_goal")
    lines = []
    for g in pick:
        who = ", ".join(f"{lanes[k]['label']} ({lanes[k].get('state')})" for k in g["lanes"] if k in lanes)
        title = "No goal said" if g["id"] == swarm_graph.NONE else g["id"]
        lines.append(f"- {title}: {who}; {g['open_items']} open item(s), {g['state']}.")
    head = f"Sessions on {goal}:" if goal else "The swarm by goal:"
    return _more().out("\n".join([head, *lines]) if lines else "No coding agent session was seen in the last 30 days.",
                       _more().here(project, "group=goal"), [], "swarm_group_goal")


def flow(project: Any) -> dict[str, Any]:
    g = _graph(project)
    names = {n["id"]: n["short"] for n in g["nodes"]}
    count: dict[tuple[str, str], int] = {}
    for e in g["edges"]:
        if e["kind"] in ("handoff", "nudge"):
            count[(e["from"], e["to"])] = count.get((e["from"], e["to"]), 0) + 1
    if not count:
        return _more().out("Nothing was handed to an agent yet on this project.", _more().here(project), [],
                           "swarm_flow")
    top = sorted(count.items(), key=lambda kv: -kv[1])[:6]
    lines = ["Who hands off to whom (the last 30 days):"] + [
        f"- {names.get(a, a)} to {names.get(b, b)}: {n}" for (a, b), n in top]
    return _more().out("\n".join(lines), _more().here(project), [], "swarm_flow")


HEALTH_RANK = {"failing": 0, "look": 1, "not_measured": 2, "waiting": 3, "ok": 4, "paused": 5, "unknown": 6}


def _trigger_line(it: dict[str, Any], place_of: dict[str, str], amap: Any) -> str:
    trig_obj = it.get("trigger") or {}
    trig = trig_obj.get("words") or amap.TRIGGERS.get(str(trig_obj.get("kind") or ""), "by hand")
    kind = amap.KINDS.get(str(it.get("kind") or ""), str(it.get("kind") or "item"))
    where = place_of.get(it["id"]) or it.get("runner") or "where it runs was not read"
    return f"- {trig} -> {it['name']} ({kind}, {it.get('health') or 'unknown'}) -> {where}"


def triggers(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import automation_map as amap

    route = f"#/p/{project.pid}/automations"
    got = amap.view(factory, project)
    rows = got.get("items") or []
    title = project.meta.get("title") or project.pid
    if not rows:
        return _more().out(f"Nothing runs by itself on {title} yet: no automation, scheduled check, CI workflow or "
                           "git hook is recorded. Open Automations to turn on a check or add a watch, or ask "
                           "\"which automations should run on this project?\".",
                           route, [], "automations_flow")
    place_of = {iid: b["label"] for b in got.get("bands") or [] for iid in b.get("items") or []}
    ranked = sorted(rows, key=lambda it: (HEALTH_RANK.get(str(it.get("health")), 9), str(it.get("name") or "")))
    lines = [f"What triggers what on {title} ({len(rows)} item(s)):"]
    lines.extend(_trigger_line(it, place_of, amap) for it in ranked[:8])
    if len(rows) > 8:
        lines.append(f"And {len(rows) - 8} more on Automations.")
    return _more().out("\n".join(lines), route, [], "automations_flow")


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    if GRAPH.search(q):
        return handed(factory, project, persona)
    if FLOW.search(q):
        return flow(project)
    m = GOAL.search(q)
    if m:
        return on_goal(project, m.group("goal"))
    if TRIGGERS.search(q):
        return triggers(factory, project)
    return None


def writes(q: str) -> bool:
    return False


__all__ = ["answer", "writes"]
