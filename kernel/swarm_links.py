"""Hand-off arrows on the swarm's lanes (FR-SWV1-AC-2): from People to the session that took a hand-off, and back.

The swarm's links were nudges only (kernel/swarm.py ``_links``). For each hand-off in the window whose taker is known
(kernel/handoff_sessions.py ``taken``: the session whose prompt holds the brief, or the one that started right after
it was copied, said inferred), ``add`` (a step of kernel/swarm_plus.py) draws an arrow from the People row at the time
it was handed to the session's row at the time it was picked up, and one back from the session to People at the time
it answered. Each is ``kind: "handoff"``, toned good once answered, serious when stalled, and open (dashed) while
unanswered. The tracker item gets ``taker`` {lane, at, inferred}, which the hand-off graph and the context panel read.

Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.agent_sessions import lane_id

MAX_HANDOFFS = 12


def taker(project: Any, t: dict[str, Any]) -> dict[str, Any] | None:
    """The session that took a hand-off, as a lane key with when and whether inferred; None when unknown."""
    from kernel import handoff_sessions

    if t.get("kind") != "handoff" or t.get("via") == "run":
        return None
    try:
        got = handoff_sessions.taken(project, str(t.get("to") or "claude-code"), t.get("at"))
    except (OSError, ValueError, KeyError):
        return None
    if not got or not got.get("id"):
        return None
    return {"lane": lane_id(str(got.get("harness") or t.get("to") or "claude-code"), str(got["id"])),
            "at": got.get("at") or t.get("at"), "inferred": bool(got.get("inferred")), "said": got.get("said")}


def _tone(t: dict[str, Any]) -> str:
    if t.get("state") == "answered":
        return "good"
    return "serious" if t.get("stalled") else "neutral"


def handoff_links(project: Any, v: dict[str, Any]) -> list[dict[str, Any]]:
    """Arrows from People to the session that took each hand-off in the window, and back when it answered."""
    rows = {r["key"] for r in v["lanes"]}
    out: list[dict[str, Any]] = []
    items = [t for t in v["tracker"] if t.get("kind") == "handoff" and str(t.get("at")) >= str(v["since"])]
    for t in items[:MAX_HANDOFFS]:
        took = taker(project, t)
        t["taker"] = took
        if took is None or took["lane"] not in rows:
            continue
        open_ = t.get("state") != "answered"
        out.append({"kind": "handoff", "item": t["id"], "from": {"row": "people", "at": t["at"]},
                    "to": {"row": took["lane"], "at": took["at"]}, "tone": _tone(t), "open": open_,
                    "inferred": took["inferred"]})
        answered = next((s for s in t.get("steps") or [] if s.get("key") == "answered" and s.get("done")), None)
        if answered and answered.get("at"):
            out.append({"kind": "handoff", "item": t["id"], "from": {"row": took["lane"], "at": took["at"]},
                        "to": {"row": "people", "at": answered["at"]}, "tone": "good", "open": False,
                        "back": True})
    return out


def add(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    """The hand-off arrows joined to the nudge arrows; every link says its kind."""
    for k in v.get("links") or []:
        k.setdefault("kind", "nudge")
    v["links"] = [*(v.get("links") or []), *handoff_links(project, v)]


__all__ = ["add", "handoff_links", "taker"]
