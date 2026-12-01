"""Did it arrive? The agent swarm's tracker and its "needs you" list (FR-SWM1, read by kernel/swarm.py).

Three kinds of item, each as steps with when and how, and when one is stalled, why and its fix:

- a **nudge** (kernel/nudge.py): sent, delivered (to which session, by which hook event), answered (the agent's reply
  to its message); stalled when it waited past its time undelivered, with the reach of its agent saying why
  (kernel/swarm_reach.py) and its fix (Connect it, or copy it in);
- a **question** put to a coding agent in the channel that no nudge carries (asked before nudges existed, or by
  Rihma for a person): sent, never delivered by a hook, said with why;
- a **hand-off** (the ledger's ``agent_handoff``): handed (copied, downloaded, launched live in Console, or filed
  for the builder cell), picked up (an agent's post refers to its task, change or message, or it was sent live into
  a session), answered (the agent reported back). The same brief to the same agent the same way within ten minutes
  is one item, counted; a copied brief nobody picked up within two hours is stalled, with Send it live.

``stuck`` puts what needs a person first: the stalled items, a session waiting on its own window, a context nearly
full, a failing automation or CI run. Reading only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import agent_channel as ch
from kernel import nudge, swarm_reach
from kernel.agent_sessions import plural
from kernel.devhandoffs import AGENT_WORDS

HANDOFF_STALL_H = 2
DUP_MIN = 10
CONTEXT_HIGH = 80
HANDOFF_WORDS = {"copy": "brief copied", "download": "brief downloaded", "console": "launched live in Console",
                 "run": "filed for the builder cell"}
STEP_WORDS = {"sent": "Sent", "delivered": "Delivered", "answered": "Answered"}


def moment(stamp: Any) -> dt.datetime | None:
    try:
        out = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return out if out.tzinfo else out.replace(tzinfo=dt.timezone.utc)


def hours(a: Any, b: Any) -> float | None:
    x, y = moment(a), moment(b)
    return (y - x).total_seconds() / 3600 if x and y else None


# -- hand-offs -------------------------------------------------------------------------------------------------------

def _refers(m: dict[str, Any], change: str | None, handoff_msg: str) -> bool:
    refs = m.get("refs") or {}
    if refs.get("message") == handoff_msg:
        return True
    if not change:
        return False
    named = [*(refs.get("tasks") or []), *(refs.get("cards") or [])]
    return change in named or change in str(m.get("text") or "")


def _grouped(project: Any) -> list[dict[str, Any]]:
    """The hand-offs from the ledger, the same one given again within ten minutes counted on the first."""
    items: list[dict[str, Any]] = []
    for rec in project.ledger().of_kind("agent_handoff"):
        ev = rec.get("event") or {}
        pl, at = ev.get("payload") or {}, str(ev.get("at") or "")
        key = (pl.get("to"), pl.get("via"), pl.get("sha256"))
        same = next((i for i in items if (i["to"], i["via"], i["sha256"]) == key
                     and (hours(i["last_at"], at) or 0) * 60 < DUP_MIN), None)
        if same:
            same["times"] += 1
            same["last_at"] = at
            same["messages"].append(pl.get("message"))
            continue
        items.append({"kind": "handoff", "id": pl.get("message"), "to": pl.get("to"), "via": pl.get("via"),
                      "sha256": pl.get("sha256"), "change": pl.get("change"), "filed": pl.get("filed"),
                      "by": pl.get("person"), "at": at, "last_at": at, "times": 1, "messages": [pl.get("message")],
                      "seq": rec.get("seq")})
    return items


def handoffs(project: Any, now: str) -> list[dict[str, Any]]:
    """Every hand-off as a tracker item, the newest first."""
    msgs = ch.read(project).get("messages") or []
    nudges = nudge.listed(project, now)
    return [_handoff_item(i, msgs, nudges, now) for i in reversed(_grouped(project))]


def _evidence(i: dict[str, Any], msgs: list[dict[str, Any]], nudges: list[dict[str, Any]]) -> dict[str, Any]:
    """What shows the hand-off was taken: an agent's posts about it, and a nudge that carried it live."""
    later = [m for m in msgs if m["author"]["kind"] == "agent" and str(m["at"]) >= i["at"]
             and any(_refers(m, i["change"], hm) for hm in i["messages"])]
    live = next((n for n in nudges if (n.get("refs") or {}).get("handoff") in i["messages"] and n.get("delivered")),
                None)
    return {"picked": later[0] if later else None, "live": live,
            "answered": next((m for m in later if m["kind"] in ("answer", "progress")), None)}


def _running(i: dict[str, Any], ev: dict[str, Any]) -> dict[str, Any]:
    picked, live = ev["picked"], ev["live"]
    if picked:
        said = f"an agent posted {picked['id']} about it"
    elif live:
        said = f"sent live into session {str(live['delivered']['session'])[:8]}"
    else:
        said = {"console": "running live in Console",
                "run": "the builder cell runs it once the change is accepted"}.get(i["via"], "no agent has picked it "
                                                                                       "up yet")
    at = (picked or {}).get("at") or ((live or {}).get("delivered") or {}).get("at")
    return {"key": "running", "word": "Picked up", "done": i["via"] == "console" or bool(picked or live), "at": at,
            "said": said, "ref": (picked or {}).get("id")}


def _state(via: str, answered: bool, running: bool) -> str:
    if answered:
        return "answered"
    if via == "console":
        return "running live"
    if running:
        return "picked up"
    return "copied" if via in ("copy", "download") else "queued"


def _handoff_item(i: dict[str, Any], msgs: list[dict[str, Any]], nudges: list[dict[str, Any]],
                  now: str) -> dict[str, Any]:
    ev = _evidence(i, msgs, nudges)
    answered = ev["answered"]
    again = f" (x{i['times']})" if i["times"] > 1 else ""
    steps = [{"key": "handed", "word": "Handed", "done": True, "at": i["at"],
              "said": f"{HANDOFF_WORDS.get(i['via'], i['via'])} by {i['by']}{again}", "ref": i["id"]},
             _running(i, ev),
             {"key": "answered", "word": "Answered", "done": bool(answered), "at": (answered or {}).get("at"),
              "said": f"{answered['author'].get('name')} reported back in {answered['id']}" if answered else
              "no report back yet", "ref": (answered or {}).get("id")}]
    waited = hours(i["at"], now) or 0
    stalled = None
    if i["via"] in ("copy", "download") and not steps[1]["done"] and waited >= HANDOFF_STALL_H:
        stalled = {"step": "running", "why": f"no agent post refers to {i['change'] or 'it'} since the brief was "
                   f"copied {round(waited)} h ago: a copied brief has no delivery of its own",
                   "fix": {"kind": "send_live", "label": "Send it live", "to": i["to"]}}
    to = "the builder cell" if i["via"] == "run" else nudge.TARGETS.get(i["to"]) or AGENT_WORDS.get(i["to"], i["to"])
    return i | {"title": f"Hand-off to {to}" + (f" for {i['change']}" if i["change"] else ""), "steps": steps,
                "state": _state(i["via"], bool(answered), steps[1]["done"]), "stalled": stalled,
                "waited_h": round(waited, 1)}


# -- nudges and questions --------------------------------------------------------------------------------------------

def nudge_item(n: dict[str, Any], reach_of: dict[str, dict[str, Any]]) -> dict[str, Any]:
    target = f"{n['to']}:{n['session']}" if n.get("session") else n["to"]
    reach = reach_of.get(target) or reach_of.get(n["to"])
    stalled = None
    if n["state"] == "sent" and n["stalled"]:
        why = (reach or {}).get("said") or "no hook of Rihmasto's reaches this agent"
        stalled = {"step": "delivered", "why": f"not delivered after {n['waited_min']} min: {why}",
                   "fix": (reach or {}).get("fix") or swarm_reach.COPY_FIX}
    who = n["target"] + (f" (session {n['session']})" if n.get("session") else "")
    return {"kind": "nudge", "id": n["id"], "title": f"{n['by']} to {who}: {n['text'][:120]}", "to": n["to"],
            "session": n.get("session"), "delivered_to": str((n.get("delivered") or {}).get("session") or "")[:8],
            "at": n["at"], "state": n["state"], "steps": [s | {"word": STEP_WORDS[s["key"]]} for s in n["steps"]],
            "stalled": stalled, "message": n["message"], "reach": reach,
            "nudge": {k: n[k] for k in ("id", "kind", "text", "by")}}


def channel_asks(project: Any, nudges: list[dict[str, Any]], reach_of: dict[str, dict[str, Any]],
                 now: str) -> list[dict[str, Any]]:
    """The questions put to coding agents in the channel that no agent answered and no nudge carries: sent, never
    delivered by a hook, and why."""
    from kernel import channel_consult

    carried = {m for n in nudges for m in [n["message"], *(n.get("also") or [])]}
    return [_question(m, reach_of, now) for m in channel_consult.waiting(project) if m["id"] not in carried]


def _question(m: dict[str, Any], reach_of: dict[str, dict[str, Any]], now: str) -> dict[str, Any]:
    to = next((t for t in m["to"] if t in nudge.TARGETS), nudge.ANY)
    reach = reach_of.get(to) or reach_of.get("claude-code")
    waited = (hours(m["at"], now) or 0) * 60
    why = (reach or {}).get("said") or "no hook of Rihmasto's reaches this agent"
    stalled = {"step": "delivered", "why": f"asked {round(waited / 60, 1)} h ago and no hook delivered it: {why}",
               "fix": (reach or {}).get("fix") or swarm_reach.COPY_FIX} if waited >= nudge.STALL_MIN else None
    steps = [{"key": "sent", "word": "Sent", "done": True, "at": m["at"], "said": "asked in the agent channel",
              "ref": m["id"]},
             {"key": "delivered", "word": "Delivered", "done": False, "at": None,
              "said": "only seen if the agent reads the channel itself"},
             {"key": "answered", "word": "Answered", "done": False, "at": None, "said": "no answer yet"}]
    return {"kind": "question", "id": m["id"], "title": f"Question to {nudge.TARGETS.get(to, to)}: "
            f"{' '.join(str(m['text']).split())[:120]}", "to": to, "session": None, "at": m["at"], "state": "sent",
            "steps": steps, "stalled": stalled, "message": m["id"], "reach": reach}


def tracker(project: Any, reach_of: dict[str, dict[str, Any]], now: str) -> list[dict[str, Any]]:
    """Every item: the stalled first, then the open, then the answered; the newest first within each."""
    nudges = nudge.listed(project, now)
    items = [nudge_item(n, reach_of) for n in nudges] + handoffs(project, now) + \
        channel_asks(project, nudges, reach_of, now)
    items.sort(key=lambda t: str(t["at"]), reverse=True)
    items.sort(key=lambda t: (t["state"] == "answered", not t.get("stalled")))
    return items


# -- needs you -------------------------------------------------------------------------------------------------------

def _short(title: str) -> str:
    return title if len(title) <= 90 else title[:87].rsplit(" ", 1)[0] + "..."


def _lane_needs(r: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    if r.get("state") == "waiting_on_you":
        doing = r.get("now_doing") or {}
        what = f" ({doing.get('tool')} {doing.get('target') or ''})".rstrip() if doing else ""
        out.append({"rule": "waiting_on_you", "lane": r["key"], "item": r["key"],
                    "said": f"{r['label']} waits for an answer in its own window{what}", "fix": None})
    ctx = r.get("context") or {}
    if ctx.get("pct") and ctx["pct"] >= CONTEXT_HIGH:
        out.append({"rule": "context_high", "lane": r["key"], "item": r["key"],
                    "said": f"{r['label']} has used {ctx['pct']}% of its context window", "fix": None})
    return out


def stuck(coding: list[dict[str, Any]], items: list[dict[str, Any]], pipes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What needs a person now, each with its evidence and its fix."""
    out = [{"rule": "not_picked_up" if t["kind"] == "handoff" else "not_hearing", "item": t["id"], "lane": t.get("to"),
            "said": f"{_short(t['title'])}: {t['stalled']['why']}", "fix": t["stalled"]["fix"]}
           for t in items if t.get("stalled")]
    for r in coding:
        out += _lane_needs(r)
    out += [{"rule": "failing", "lane": p["key"], "item": p["key"],
             "said": f"{p['label']}: {plural(p['failed'], 'failed run')} in this window", "fix": None}
            for p in pipes if p.get("failed")]
    return out


__all__ = ["CONTEXT_HIGH", "HANDOFF_WORDS", "channel_asks", "handoffs", "hours", "moment", "nudge_item", "stuck",
           "tracker"]
