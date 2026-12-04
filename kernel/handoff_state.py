"""Where each hand-off stands (FR-STA1, FB-0024): copied, picked up, working, answered, done, or stale with what to do.

The owner could not tell whether a hand-off worked: the ledger said "copied" three times in eight seconds and the
agent's progress post named no task. This module reads, by rule, what the records say after each hand-off:

- **copied**: the ledger's ``agent_handoff``; copies to the same agent for the same task within ``MERGE_S`` are one
  hand-off (``copies`` says how many); the step is said as it was given (``VIA_WORDS``: "Copied", "Downloaded",
  "Launched live" for a brief launched live in the Console), its id kept for the order;
- **picked up**: a ``handoff_read`` record (the agent fetched the brief through Rihmasto's tools) or the agent's
  first post in the project's channel after it;
- **working**: a progress post by that agent after it;
- **answered**: a post by that agent that names the task (certain), else the first post by the same harness
  within ``INFER_S`` (``inferred``: shown dashed, never moving the task by itself);
- **done**: the task merged, or marked done (tasks.json);
- **stale**: nothing came after copied for ``STALE_COPY_S``, or after working for ``STALE_WORK_S``; it says so in
  words and offers the next steps (copy again, launch it in the Console, ask the agent; for a Console launch, open
  the Console run or ask the agent).

Reading only; the times are the records' own and "now" is the factory's clock.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.devhandoffs import AGENT_WORDS
from kernel.graph_records import object_of as _d
from kernel.project_scan import _at  # a record's time, aware

MERGE_S = 600
INFER_S = 2 * 3600
STALE_COPY_S = 30 * 60
STALE_WORK_S = 2 * 3600
STEPS = ("copied", "picked_up", "working", "answered", "done")
STEP_WORDS = {"copied": "Copied", "picked_up": "Picked up", "working": "Working", "answered": "Answered",
              "done": "Done", "stale": "Nothing came back yet"}
VIA_WORDS = {"copy": "Copied", "download": "Downloaded", "console": "Launched live", "run": "Sent to the builder cell",
             "session": "Sent into a session"}   # a hand-off into a chosen running session (FR-SWM2-AC-5)
SHOWN = 20


def via_word(via: Any) -> str:
    """How the hand-off was given, as its first step is said."""
    return VIA_WORDS.get(str(via or "copy"), STEP_WORDS["copied"])


def _given(rec: dict[str, Any], messages: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """One agent_handoff record as a hand-off: to whom, for which task, when; None for a run through the cell."""
    ev = _d(rec.get("event"))
    pl = _d(ev.get("payload"))
    if pl.get("via") == "run":
        return None                        # a run through the builder cell is the board's own card
    msg = messages.get(str(pl.get("message"))) or {}
    tasks = _d(msg.get("refs")).get("tasks") or []
    at = ev.get("at") or msg.get("at")
    return {"handoff": str(pl.get("message") or f"seq-{rec.get('seq')}"), "to": str(pl.get("to") or "generic"),
            "via": pl.get("via"), "task": str(tasks[0]) if tasks else (str(pl.get("change") or "") or None),
            "by": pl.get("person"), "at": at, "last_copy": at, "copies": 1, "seq": rec.get("seq")}


def _repeat(out: list[dict[str, Any]], h: dict[str, Any]) -> dict[str, Any] | None:
    """The hand-off this one repeats: the same agent and task, copied again within MERGE_S."""
    last = next((x for x in reversed(out) if x["to"] == h["to"] and x["task"] == h["task"]), None)
    t0, t1 = (_at(last["last_copy"]) if last else None), _at(h["at"])
    return last if last and t0 and t1 and (t1 - t0).total_seconds() <= MERGE_S else None


def _copies(project: Any, messages: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The hand-offs, repeat copies to the same agent for the same task merged into one."""
    out: list[dict[str, Any]] = []
    for rec in project.ledger().of_kind("agent_handoff"):
        h = _given(rec, messages)
        if h is None:
            continue
        again = _repeat(out, h)
        if again:
            again["copies"] += 1
            again["last_copy"] = h["at"]
        else:
            out.append(h)
    return out


def _harness(author: dict[str, Any]) -> str:
    return str(author.get("harness") or author.get("name") or "").lower()


def _theirs(h: dict[str, Any], m: dict[str, Any], start: dt.datetime, until: dt.datetime | None) -> bool:
    """A post by the agent the work went to, after the hand-off and before the next one to it."""
    t = _at(m.get("at"))
    in_time = t is not None and t >= start and (until is None or t < until)
    return in_time and h["to"] in ("generic", _harness(_d(m.get("author"))))


def _names(h: dict[str, Any], m: dict[str, Any]) -> bool:
    task = h["task"]
    return bool(task) and (task in (_d(m.get("refs")).get("tasks") or []) or task in str(m.get("text") or ""))


def _replies(h: dict[str, Any], agents: list[dict[str, Any]], until: dt.datetime | None) -> dict[str, Any]:
    start = _at(h["at"])
    if start is None:
        return {"any": [], "named": [], "early": [], "progress": []}
    mine = [m for m in agents if _theirs(h, m, start, until)]
    return {"any": mine, "named": [m for m in mine if _names(h, m)],
            "early": [m for m in mine
                      if (t := _at(m.get("at"))) is not None and (t - start).total_seconds() <= INFER_S],
            "progress": [m for m in mine if m.get("kind") in ("progress", "status")]}


def _done(project: Any, task: str | None) -> dict[str, Any] | None:
    if not task:
        return None
    if task.startswith("RW-"):      # an agent review is done once its findings report is filed (FR-ARV1)
        return __import__("kernel.agent_review", fromlist=["done_step"]).done_step(project, task)
    st = _d(_d(project.read("tasks.json", {})).get(task))
    if st.get("status") in ("merged", "done"):
        return {"at": st.get("merged_at") or st.get("at") or st.get("updated"), "evidence": f"{task} is {st['status']}"}
    return None


def _links(project: Any) -> dict[str, str]:
    """Replies a person linked to a hand-off (``handoff_linked``): hand-off -> message."""
    out = {}
    for rec in project.ledger().of_kind("handoff_linked"):
        pl = _d(_d(rec.get("event")).get("payload"))
        if pl.get("handoff") and pl.get("message"):
            out[str(pl["handoff"])] = str(pl["message"])
    return out


def _reads(project: Any) -> list[dict[str, Any]]:
    return [_d(_d(r.get("event")).get("payload")) | {"at": _d(r.get("event")).get("at")}
            for r in project.ledger().of_kind("handoff_read")]


def _step(sid: str, at: Any, evidence: str, inferred: bool = False, ref: str | None = None,
          word: str | None = None) -> dict[str, Any]:
    return {"id": sid, "word": word or STEP_WORDS[sid], "at": at, "evidence": evidence[:240], "inferred": inferred,
            "ref": ref}


def _picked(h: dict[str, Any], r: dict[str, Any], reads: list[dict[str, Any]], who: str) -> dict[str, Any] | None:
    start = _at(h["at"])
    read = next((x for x in reads if start and (t := _at(x.get("at"))) and t >= start
                 and str(x.get("to") or h["to"]) == h["to"]), None)
    if read:
        return _step("picked_up", read["at"], f"{who} fetched the brief through Rihmasto's tools")
    first = r["any"][0] if r["any"] else None
    if first is None:
        return None
    return _step("picked_up", first.get("at"), f"{who} posted in the channel after it", ref=first["id"])


def _answered(h: dict[str, Any], r: dict[str, Any], answer: dict[str, Any] | None, who: str) -> dict[str, Any] | None:
    """The answer: linked by a person, else a reply naming the task, else the agent's first reply (inferred)."""
    if answer:
        return _step("answered", answer.get("at"), f"linked by a person: {answer.get('text') or ''}", ref=answer["id"])
    if r["named"]:
        m = r["named"][0]
        return _step("answered", m.get("at"), str(m.get("text") or ""), ref=m["id"])
    if r["early"]:
        m = r["early"][0]
        return _step("answered", m.get("at"), f"{who} posted {_ago(_at(h['at']), _at(m.get('at')))} later, naming "
                     f"no task: {m.get('text') or ''}", inferred=True, ref=m["id"])
    return None


def _session_steps(project: Any, h: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Picked up and working, as the agent's sessions say (kernel/handoff_sessions.py, FB-0024)."""
    from kernel import handoff_sessions

    took = handoff_sessions.taken(project, h["to"], h["at"])
    if not took:
        return None, None
    picked = _step("picked_up", took["at"], took["said"], inferred=took["inferred"], ref=took["id"])
    if not took["active"]:
        return picked, None
    doing = f": {took['doing']}" if took.get("doing") else ""
    return picked, _step("working", took["last_active_at"], f"session {took['id']} is active now{doing}",
                         inferred=took["inferred"], ref=took["id"])


def _steps(project: Any, h: dict[str, Any], r: dict[str, Any], linked: str | None,
           reads: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    who = AGENT_WORDS.get(h["to"], h["to"])
    merged = f" ({h['copies']} copies, merged)" if h["copies"] > 1 else ""
    m = r["progress"][-1] if r["progress"] else None
    done = _done(project, h["task"])
    picked = _picked(h, r, reads, who)
    s_picked, s_working = (None, None) if picked and m else _session_steps(project, h)
    given = via_word(h["via"])
    steps = [_step("copied", h["at"], f"handed to {who} by {h['by'] or 'a person'} ({given.lower()}){merged}",
                   ref=h["handoff"], word=given),
             picked or s_picked,
             _step("working", m.get("at"), str(m.get("text") or "a progress post"), ref=m["id"]) if m else s_working,
             _answered(h, r, by_id.get(linked) if linked else None, who),
             _step("done", done["at"], done["evidence"]) if done else None]
    return [x for x in steps if x]


def _ago(a: dt.datetime | None, b: dt.datetime | None) -> str:
    if not a or not b:
        return "some time"
    mins = max(0, int((b - a).total_seconds() // 60))
    return f"{mins} min" if mins < 120 else f"{mins // 60} h"


def _stale(steps: list[dict[str, Any]], now: dt.datetime) -> bool:
    current = steps[-1]
    t = _at(current["at"])
    if t is None or current["id"] in ("answered", "done"):
        return False
    limit = STALE_COPY_S if current["id"] in ("copied", "picked_up") else STALE_WORK_S
    return (now - t).total_seconds() > limit


def _next(pid: str, h: dict[str, Any], current: str, stale: bool, inferred: bool) -> list[dict[str, Any]]:
    task = h["task"]
    review = bool(task) and str(task).startswith("RW-")     # an agent review: its view, never a task's (FR-ARV1)
    again = f"#/p/{pid}/agent_reviews" if review else f"#/p/{pid}/tasks/{task}" if task else f"#/p/{pid}/agents"
    if current == "done":
        return []
    if current == "answered":
        acts = [{"id": "open_reply", "label": "Open the reply", "href": f"#/p/{pid}/agents"}]
        if inferred:
            acts.insert(0, {"id": "link_reply", "label": "Link this reply", "op": "link_handoff"})
        if task and not review:
            acts.append({"id": "mark_done", "label": "Mark the task done with evidence",
                         "href": f"#/p/{pid}/tasks/{task}"})
        return acts
    if stale and h.get("via") == "console":       # launched live: the run is in the Console, not a copied brief
        return [{"id": "open_console", "label": "Open the Console run", "href": f"#/p/{pid}/console"},
                {"id": "ask_agent", "label": "Ask the agent in the channel", "href": f"#/p/{pid}/agents"}]
    if stale:
        return [{"id": "copy_again", "label": "Copy the brief again", "href": again},
                {"id": "launch_console", "label": "Launch it in the Console", "href": f"#/p/{pid}/console"},
                {"id": "ask_agent", "label": "Ask the agent in the channel", "href": f"#/p/{pid}/agents"}]
    return [{"id": "follow", "label": "Follow it in the channel", "href": f"#/p/{pid}/agents"}]


def states(project: Any) -> list[dict[str, Any]]:
    """Every hand-off of the project, newest first, with its steps, where it stands and what to do next."""
    from kernel import agent_channel as ch

    msgs = ch.read(project)["messages"]
    by_id = {m["id"]: m for m in msgs}
    agents = [m for m in msgs if _d(m.get("author")).get("kind") == "agent"]
    handoffs = _copies(project, by_id)
    linked, reads = _links(project), _reads(project)
    now = project.factory.clock.now()
    out = []
    for i, h in enumerate(handoffs):
        until = _at(handoffs[i + 1]["at"]) if i + 1 < len(handoffs) and handoffs[i + 1]["to"] == h["to"] else None
        steps = _steps(project, h, _replies(h, agents, until), linked.get(h["handoff"]), reads, by_id)
        stale = _stale(steps, now)
        current = steps[-1]
        inferred = bool(current.get("inferred"))
        out.append({**{k: h[k] for k in ("handoff", "to", "via", "task", "by", "at", "copies")},
                    "agent": AGENT_WORDS.get(h["to"], h["to"]), "via_word": via_word(h["via"]), "steps": steps,
                    "current": current["id"],
                    "stale": stale, "inferred": inferred,
                    "said": said(h, current, stale), "next": _next(project.pid, h, current["id"], stale, inferred)})
    out.reverse()
    return out[:SHOWN]


def said(h: dict[str, Any], current: dict[str, Any], stale: bool) -> str:
    who = AGENT_WORDS.get(h["to"], h["to"])
    what = f"{h['task']} to {who}" if h["task"] else f"work to {who}"
    if stale:
        return f"Handed {what}: nothing came back yet since {current['word'].lower()}."
    guess = (" (inferred: link the reply if it is this one)" if current["id"] == "answered"
             else " (inferred from a session that started after it)")
    word = current["word"].lower() + (guess if current.get("inferred") else "")
    return f"Handed {what}: {word}."


def link(project: Any, handoff: str, message: str, *, person: str, persona: str) -> dict[str, Any]:
    """A person says which channel message answered a hand-off: the answer becomes certain. Signed."""
    from kernel import agent_channel as ch
    from kernel.people import is_person

    if not is_person(person):
        raise ValueError(f"{person!r} is not a person: a person links a reply to a hand-off")
    ids = {m["id"] for m in ch.read(project)["messages"]}
    if message not in ids:
        raise ValueError(f"no message {message} in this project's channel")
    if not any(s["handoff"] == handoff for s in states(project)):
        raise ValueError(f"no hand-off {handoff} in this project")
    project.log("handoff_linked", {"handoff": handoff, "message": message, "person": person.strip(),
                                   "persona": persona})
    return {"handoff": handoff, "message": message}


__all__ = ["STEPS", "VIA_WORDS", "link", "said", "states", "via_word"]
