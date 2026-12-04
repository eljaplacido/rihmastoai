"""The write sweep's resolvers that read a record to act on (tools/write_sweep.py, FR-SWP1), each from its kernel
reader.

Each looks through the copy's projects (the main one first, then the adopted one, then the rest) for the record the
operation acts on, read the way its own cockpit view or Ask Rihma answer reads it, and returns that project and the
arguments; with none it raises NotPressed("nothing") naming what it looked for. A record whose act reaches outside
the copy (a coding agent's own configuration on this machine) is not pressed, with that reason.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, _projects, adopted_project, main_project

Found = tuple[Any, dict[str, Any]]


def _ordered(factory: Any) -> list[Any]:
    first = [main_project(factory), adopted_project(factory)]
    seen = {p.pid for p in first if p is not None}
    return [p for p in first if p is not None] + [p for p in _projects(factory) if p.pid not in seen]


def _any(factory: Any, read: Callable[[Any], dict[str, Any] | None], what: str) -> Found:
    """The first project whose record ``read`` finds, and the arguments; NotPressed naming ``what`` when none."""
    for project in _ordered(factory):
        args = read(project)
        if args:
            return project, args
    raise NotPressed("nothing", what)


def _one(rows: list[Any], key: str = "id") -> Any:
    return next((r.get(key) if isinstance(r, dict) else r for r in rows if (r.get(key) if isinstance(r, dict) else r)),
                None)


# -- on a project -------------------------------------------------------------------------------------------

def agent_optimisation(f: Any) -> Found:
    from kernel import agentops_actions as ops

    def read(p: Any) -> dict[str, Any] | None:
        rows = [x for x in ops.read(f, pid=p.pid, window="30d", context=False).get("proposals") or []
                if x.get("project") == p.pid and not x.get("card")]
        return {"proposal": rows[0]["id"]} if rows else None
    return _any(f, read, "an agent optimisation proposal not yet filed")


def actions_waiting(f: Any) -> Found:
    from kernel import action_gate

    def read(p: Any) -> dict[str, Any] | None:
        rows = [r["id"] for r in action_gate.list_requests(p, state="pending") if r.get("risk") != "critical"]
        return {"ids": rows[:3], "verdict": "approve"} if rows else None
    return _any(f, read, "an agent action waiting (not critical)")


def guest_suggestion(f: Any) -> Found:
    from kernel import observe

    rows = observe.suggestions(f, state="waiting")
    if not rows:
        raise NotPressed("nothing", "a guest's suggestion waiting")
    return f.project(rows[0]["project"]), {"suggestion": rows[0]["id"], "verdict": "accept"}


def old_plan(f: Any) -> Found:
    from kernel import native_sources as ns
    from kernel.native_apply import view

    def read(p: Any) -> dict[str, Any] | None:
        if not ns.applies(p):
            return None
        v = view(p)
        path = _one([s for s in v.get("stale") or [] if s["path"] not in (v.get("use_anyway") or [])], "path")
        return {"path": path} if path else None
    return _any(f, read, "a planning document judged old")


def secret_files(f: Any) -> Found:
    from kernel.checks import secret_hits

    def read(p: Any) -> dict[str, Any] | None:
        name = _one(secret_hits.read(p)["files"], "file")
        return {"files": [name], "verdict": "fixture", "reason": "the write sweep"} if name else None
    return _any(f, read, "a file the secret scan flagged")


def graph_group(f: Any) -> Found:
    from kernel.graph_view import parse_filters, project_view

    def read(p: Any) -> dict[str, Any] | None:
        view = project_view(p, parse_filters({"cluster": "auto", "audience": "assistant", "limit": "60"}))
        for c in view.get("clusters") or []:
            members = [m for m in c.get("members") or [] if not str(m).startswith("gap:")][:50]
            if members:
                return {"name": f"Swept {c.get('label') or 'group'}"[:80], "members": members}
        return None
    return _any(f, read, "a cluster on the knowledge graph")


def handoff_reply(f: Any) -> Found:
    from kernel import agent_channel, handoff_state

    def read(p: Any) -> dict[str, Any] | None:
        handoff = _one(handoff_state.states(p), "handoff")
        message = _one(agent_channel.read(p)["messages"])
        return {"handoff": handoff, "message": message} if handoff and message else None
    return _any(f, read, "a hand-off and a channel message to link to it")


def signal_place(f: Any) -> Found:
    from kernel import signal_view

    rows = [r for r in signal_view.square(f, None).get("proposals") or [] if r.get("project") and r.get("key")]
    if not rows:
        raise NotPressed("nothing", "a place its users talk, read from its files")
    return f.project(rows[0]["project"]), {"source": rows[0]["key"]}


def signal_theme(f: Any) -> Found:
    from kernel import signal_view

    rows = [t for t in signal_view.square(f, None).get("themes") or [] if not t.get("change") and t.get("open")]
    if not rows:
        raise NotPressed("nothing", "a signal theme with open signals and no change yet")
    return f.project(rows[0]["project"]), {"theme": rows[0]["key"]}


def posture_suggestion(f: Any) -> Found:
    from kernel.gnomon_posture import view as gp_view

    def read(p: Any) -> dict[str, Any] | None:
        sid = _one([s for s in gp_view.build(f, p, persona="developer").get("suggestions") or [] if not s.get("card")])
        return {"suggestion": sid} if sid else None
    return _any(f, read, "a Gnomon posture suggestion not yet filed")


def eval_finding(f: Any) -> Found:
    from kernel.gnomon_evals_run import findings

    def read(p: Any) -> dict[str, Any] | None:
        fid = _one([x for x in findings(p) if not x.get("card")])
        return {"eval_finding": fid} if fid else None
    return _any(f, read, "an eval finding not yet a change")


def mapped_source(f: Any) -> Found:
    from kernel import native_sources as ns

    def read(p: Any) -> dict[str, Any] | None:
        sid = _one(ns.active(p)) if ns.applies(p) else None
        return {"source": sid, "reason": "the write sweep"} if sid else None
    return _any(f, read, "a source of the project's own, mapped")


def nudge_sent(f: Any) -> Found:
    from kernel import nudge

    def read(p: Any) -> dict[str, Any] | None:
        nid = _one([n for n in nudge.listed(p) if n.get("state") == "sent"])
        return {"nudge": nid} if nid else None
    return _any(f, read, "a nudge sent and not yet delivered")


# -- Rihmasto-wide ------------------------------------------------------------------------------------------

def connection_off(f: Any) -> Found:
    from kernel import itdata_project

    rows = [x for x in itdata_project.platform_view(f, stores=False)["items"] if (x.get("disable") or {}).get("how")]
    if not rows:
        raise NotPressed("nothing", "a connection with a switch of its own")
    return None, {"item": rows[0]["id"], "reason": "the write sweep"}


def credential(f: Any) -> Found:
    from kernel import itdata_project

    name = _one(itdata_project.platform_view(f, stores=False).get("credentials") or [], "name")
    if not name:
        raise NotPressed("nothing", "a credential named here")
    return None, {"credential": name, "days": 30}


def fix_waiting(f: Any) -> Found:
    from kernel import fixes_hub

    rows = [r for r in fixes_hub.suggest(f) if r.get("projects")]
    if not rows:
        raise NotPressed("nothing", "a fix Rihma suggests")
    return None, {"fixes": [rows[0]["id"]], "projects": rows[0]["projects"][:1]}


def batch_running(f: Any) -> Found:
    from kernel import batch_jobs

    bid = _one([b for b in batch_jobs.live(f) if b.get("state") == "running"])
    if not bid:
        raise NotPressed("nothing", "a batch running")
    return None, {"batch": bid}


def connection_made(f: Any) -> Found:
    """A connection Rihmasto made that it takes back inside the copy (its own list of machines); a coding agent's
    own configuration on this machine (Claude Code's, Cursor's) is not pressed."""
    from kernel import connect_actions, connect_items

    rows = [x for x in connect_items.describe(f, connect_actions.inventory(f, None)) if x.get("disconnect")]
    inside = [x for x in rows if x["disconnect"].get("how") in ("machine", "turn_off")]
    if not inside:
        if rows:
            raise NotPressed("machine", f"disconnecting {rows[0]['id']} edits a coding agent's own configuration")
        raise NotPressed("nothing", "a connection Rihmasto made")
    x = inside[0]
    return None, {"item": x["id"], **({"project": x["projects"][0]} if x.get("projects") else {}),
                  "reason": "the write sweep"}


def review_item(f: Any) -> Found:
    from kernel import review, review_marks

    def ok(i: dict[str, Any]) -> bool:
        try:
            kind = review_marks.parse_item(i["id"])[1]
        except ValueError:
            return False
        return kind != "card" and not i.get("reviewed")     # a card is decided, never marked

    seen = review.review(f, person="Sweep Tester", persona="developer", diffs=False)
    iid = _one([i for g in seen["groups"] for i in g["items"] if ok(i)])
    if not iid:
        raise NotPressed("nothing", "a review item not yet marked")
    return None, {"items": [iid]}


RECORDS: dict[str, Callable[[Any], Found]] = {
    "file_agent_optimisation": agent_optimisation, "actions_decide_batch": actions_waiting,
    "observe_suggestion": guest_suggestion, "use_old_plan": old_plan, "mark_check_secret": secret_files,
    "name_group": graph_group, "link_handoff": handoff_reply, "connect_signal_source": signal_place,
    "theme_to_change": signal_theme, "file_posture_suggestion": posture_suggestion,
    "eval_finding_change": eval_finding, "stop_source": mapped_source, "withdraw_nudge": nudge_sent,
    "disable_connection": connection_off, "remind_rotation": credential, "apply_fixes": fix_waiting,
    "cancel_batch": batch_running, "disconnect_connection": connection_made, "mark_reviewed": review_item,
}
