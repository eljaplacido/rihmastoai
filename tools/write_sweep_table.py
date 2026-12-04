"""The write sweep's arguments op by op (tools/write_sweep.py, FR-SWP1): each resolver reads the copy's own records
and returns the project and the arguments, or raises NotPressed with what is missing. The projects it acts on and the
reasons are tools/write_sweep_args.py.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_acts import ACTS  # the Board, scan proposals, the Square's signals and themes, Try it, feedback
from write_sweep_areas import AREAS  # official copy, development, deployments, cloud agents, insights in
from write_sweep_args import (
    PERSON,
    NotPressed,
    _first,
    _inside_copy,
    _projects,
    adopted_project,
    idea_project,
    main_project,
    spare_project,
)
from write_sweep_more import MORE  # epics, related projects, causes, detected integrations, models, folders
from write_sweep_records import RECORDS  # the resolvers that read a record, op by op

# -- the arguments, op by op -------------------------------------------------------------------------------

Resolver = Callable[[Any], tuple[Any, dict[str, Any]]]


def _on(which: Callable[[Any], Any], args: dict[str, Any] | Callable[[Any], dict[str, Any]]) -> Resolver:
    def resolve(factory: Any) -> tuple[Any, dict[str, Any]]:
        project = which(factory)
        if project is None:
            raise NotPressed("nothing", "no project of the home fits it")
        return project, (args(project) if callable(args) else dict(args))
    return resolve


def _rihmasto(args: dict[str, Any] | Callable[[Any], dict[str, Any]]) -> Resolver:
    def resolve(factory: Any) -> tuple[Any, dict[str, Any]]:
        return None, (args(factory) if callable(args) else dict(args))
    return resolve


M, A, IDEA, S = main_project, adopted_project, idea_project, spare_project
REASON = "the write sweep"


def _suggestion(p: Any) -> dict[str, Any]:
    from kernel.automation_suggest import scan

    rows = [x for x in scan(p.factory, p.pid).get("suggestions") or [] if x.get("state") == "offered"]
    return {"suggestion": _first(rows, "an automation suggestion offered")}


def _archived(p: Any) -> str:
    """The spare project's id, archived first (by the kernel, signed): a project is removed only once archived."""
    from kernel.project_archive import archive, is_archived

    if not is_archived(p):
        archive(p.factory, p.pid, person=PERSON, persona="it", reason="the write sweep: archived before removing")
    return p.pid


def _automation(f: Any) -> str:
    from kernel.automations import automations

    return _first([a for a in automations(f) if a.get("state") != "removed"], "an automation")


def _check(p: Any) -> str:
    from kernel.checks.store import catalogue, enabled

    on = sorted(enabled(p))
    if on:
        return on[0]
    return _first([k for k, c in catalogue().items() if not getattr(c, "runs_code", False)], "a check")


def _finding(p: Any, kind: str | None = None) -> str:
    from kernel.assistant_live import open_findings

    rows = [f for f in open_findings(p) if kind is None or kind in str(f.get("kind") or f.get("category") or "")]
    return _first(rows, f"an open {kind + ' ' if kind else ''}finding of the assessment")


# Set up items whose click reaches outside the copy: connecting an IDE writes the user's own agent configuration
# (claude mcp add, ~/.cursor/mcp.json, the repository's .claude settings); checking destinations calls the deployed
# service and its cloud (kernel/destinations_feedback.py)
SETUP_OUTSIDE = {"ai_tools": "machine", "destinations": "outside"}


def _offered(p: Any) -> str:
    from kernel.project_setup import checklist

    rows = [i for i in checklist(p.factory, p.pid)["items"] if i["state"] == "offered" and i["action"]["kind"] == "do"]
    inside = [i for i in rows if i["id"] not in SETUP_OUTSIDE]
    if rows and not inside:
        raise NotPressed(SETUP_OUTSIDE[rows[0]["id"]], f"setup item {rows[0]['id']}")
    return _first(inside, "a Set up item offered by one click")


def _released(f: Any) -> Any:
    found = [p for p in _projects(f) if p.ledger().of_kind("release_done")]
    return found[0] if found else None


def _modules(p: Any, module: str, *, on: bool = True) -> list[str]:
    """Its module set with ``module`` on (or off, for the operation that turns it on again later), every other kept."""
    from kernel.modules import enabled

    now = [m for m in enabled(p) if m != module]
    return now + [module] if on else now


def _alignment_item(p: Any) -> str:
    from kernel.alignment_records import view

    rows = [i for g in (view(p).get("groups") or []) for i in (g.get("items") or []) if i.get("status") == "open"]
    return _first(rows, "an open alignment item")


def _task(p: Any) -> str:
    state = p.read("tasks.json", {}) or {}
    ids = [t["id"] for t in (p.read("contract.json") or {}).get("tasks") or []]
    return _first([t for t in ids if (state.get(t) or {}).get("status") not in ("merged", "done")], "a task not done")


def _hitl_ask(p: Any) -> str:
    from kernel import hitl

    return _first(hitl.asks(p, state="open"), "an open ask")


def _hitl_link(p: Any) -> str:
    from kernel import hitl_links

    return _first([x for x in hitl_links.links(p.factory, p.pid) if not x.get("revoked")], "a reviewer link")


def _observe_link(f: Any) -> str:
    from kernel import observe

    return _first([x for x in observe.links(f) if not x.get("revoked")], "a share link")


def _epic(p: Any) -> str:
    from kernel import epics

    return _first(epics.epics(p), "an epic")


def _signal(f: Any) -> str:
    from kernel.signals import signals

    return _first(signals(f, state="new"), "a new signal")


def _source(p: Any) -> str:
    from kernel import signal_sources

    return _first(signal_sources.sources(p), "a connected signal source")


def _message(p: Any) -> str:
    from kernel import agent_channel

    rows = [m for m in agent_channel.messages(p) if m.get("kind") in ("proposal", "propose", "request_gate")]
    return _first(rows, "a channel proposal to settle")


def _delegation(p: Any) -> str:
    from kernel.delegation import delegations

    return _first([d for d in delegations(p) if d.get("state") == "active"], "an active delegation")


def _of(module: str, fn: str, what: str, **kw: Any) -> Callable[[Any], str]:
    def get(f: Any) -> str:
        rows = getattr(__import__(f"kernel.{module}", fromlist=[fn]), fn)(f, **kw)
        return _first(rows, what)
    return get


def _guarded(project: Any, args: dict[str, Any]) -> dict[str, Any]:
    if not _inside_copy(project):
        raise NotPressed("folder", project.pid)
    return args


TABLE: dict[str, Resolver] = {
    "archive_project": _on(S, {"reason": REASON}), "restore_project": _on(S, {}),
    "remove_project": _on(S, lambda p: {"confirm": _archived(p)}),
    "setup_step": _on(M, lambda p: _guarded(p, {"item": _offered(p)})),
    "accept_suggestion": _on(M, _suggestion), "dismiss_suggestion": _on(A, _suggestion),
    "add_automation": _on(M, lambda p: {"automation": _draft(p, "every night run the tests and tell me on Teams if the"
                                                                "y fail")}),
    **{op: _rihmasto(lambda f: {"automation_id": _automation(f)})
       for op in ("pause_automation", "resume_automation", "run_automation", "dry_run_automation")},
    "remove_automation": _rihmasto(lambda f: {"automation_id": _automation(f)}),
    "set_tags": _on(M, {"tags": ["sweep"]}),
    "enable_check": _on(M, {"check": "secrets", "every": "1d"}),
    "disable_check": _on(M, {"check": "secrets"}), "run_check": _on(M, {"check": "secrets"}),
    "pause_check": _on(M, {"check": "secrets", "reason": REASON}), "resume_check": _on(M, {"check": "secrets"}),
    "align_scan": _on(A, lambda p: _guarded(p, {})), "review_done": _rihmasto({}),
    "build_outputs": _on(M, {}), "build_pack": _on(_released, {}), "run_assessment": _on(A, lambda p: _guarded(p, {})),
    "dismiss_finding": _on(A, lambda p: {"finding": _finding(p), "verdict": "not_relevant", "reason": REASON}),
    "mark_secret": _on(A, lambda p: {"finding": _finding(p, "secret"), "verdict": "fixture", "reason": REASON}),
    "map_runner": _on(A, lambda p: _guarded(p, {"command": "python -m pytest -q"})),
    "stop_autopilot": _on(M, {"reason": REASON}), "pause_channel": _on(A, {"reason": REASON}),
    "ask_agent": _on(A, {"text": "Which tests cover the stock levels?"}),
    "log_signal": _rihmasto({"text": "The loans list also needs a due date column.", "channel": "manual"}),
    "set_watch": _on(A, {}),
    "record_agent_ops_audit": _rihmasto({}),
    "set_model_price": _rihmasto({"model": "example-model", "input": 1.0, "output": 2.0}),
    "create_epic": _on(M, {"title": "Swept epic"}),
    "link_epic": _on(M, lambda p: {"epic": _epic(p), "owner": "Example Owner"}),
    "hitl_ask": _on(M, {"text": "Is the weekly report enough for the warehouse?", "to_persona": "business_owner"}),
    "hitl_answer": _on(M, lambda p: {"ask": _hitl_ask(p), "answer": "yes"}),
    "hitl_send": _on(M, lambda p: {"ask": _hitl_ask(p)}),
    "hitl_link": _on(M, lambda p: {"name": "Reviewer Example", "asks": [_hitl_ask(p)]}),
    "hitl_revoke": _on(M, lambda p: {"link": _hitl_link(p)}), "hitl_nudge": _on(M, {}),
    "hitl_enforce": _on(M, {"family": "quality", "level": "require"}),
    "approval_rules": _on(M, {"preset": "balanced", "reason": REASON}),
    "apply_it_checks": _on(M, {}), "run_it_checks": _on(M, {}),
    "change_it_check": _on(M, {"check": "secrets", "action": "add", "why": REASON}),
    "set_it_types": _on(M, {"types": ["web_service"]}),
    "change_it_default": _rihmasto({"type": "web_service", "check": "secrets", "action": "add", "why": REASON}),
    "run_assessment_now": _on(M, {"target": "alignment"}),
    "toggle_evalset": _on(M, {"set": "gnomon:security", "on": True}),
    "align_triage": _on(A, lambda p: {"do": "defer", "items": [_alignment_item(p)]}),
    "observe_link": _rihmasto({"scope": "platform", "hours": 1}),
    "observe_revoke": _rihmasto(lambda f: {"link": _observe_link(f)}), "observe_presence": _rihmasto({"paused": True}),
    "map_source": _on(A, lambda p: _guarded(p, {"key": _detected(p)})),
    "read_sources": _on(A, lambda p: _guarded(p, {})),
    "start_task": _on(A, lambda p: {"item": _task(p)}),
    "mark_task_done": _on(A, lambda p: {"item": _task(p), "evidence": "the sweep's own run"}),
    "hand_off_task": _on(A, lambda p: {"item": _task(p), "to": "claude-code"}),
    "add_part": _on(A, lambda p: _guarded(p, {"path": _subfolder(p)})),
    "report_feedback": _rihmasto({"words": "The Board takes a while to open."}),
    "update_feedback": _rihmasto(lambda f: {"feedback": _of("feedback_loop", "items", "a feedback item")(f),
                                           "state": "being fixed"}),
    "nudge_agent": _on(A, {"to": "claude-code", "text": "Please re-run the stock tests."}),
    "remove_part": _on(A, lambda p: {"remove": _first(p.meta.get("parts") or [], "a part", "path")}),
    "set_kind": _on(M, {"kind": "web_service", "reason": REASON}),
    "record_playtest": _on(M, {"subsystem": "*", "verdict": "passed"}),
    "file_change": _on(M, {"text": "Rename the loans list to Equipment on loan."}),
    "read_areas": _on(A, lambda p: _guarded(p, {})), "scan_project": _on(A, lambda p: _guarded(p, {})),
    "set_models_preset": _rihmasto({"preset": "ollama"}),
    "set_automation_mode": _on(M, {"mode": "audit"}),
    **{op: _on(M, lambda p: {"source": _source(p)}) for op in ("read_signal_source", "stop_signal_source")},
    "mark_signal": _rihmasto(lambda f: {"signal": _signal(f), "verdict": "noise", "reason": REASON}),
    "apply_decisions": _rihmasto({}),
    "register_machine": _rihmasto(lambda f: {"project": main_project(f).pid, "name": "build-runner",
                                             "address": "127.0.0.1"}),
    "set_connect_mode": _rihmasto({"mode": "audit"}),
    "record_agent_rules": _on(A, lambda p: _guarded(p, {})),
    "set_govern_mode": _rihmasto({"area": "assessment", "mode": "audit", "reason": REASON}),
    "anchor_ledger": _on(M, {}),
    "set_enforcement_preset": _on(M, {"preset": "advise", "reason": REASON}),
    "set_autonomy": _on(M, {"level": 2, "reason": REASON}), "set_tracking": _on(M, {"checkpoints": [5], "hold": True}),
    "look_checkpoint": _on(M, lambda p: {"stage": _checkpoint(p)}),
    "start_autopilot": _on(M, {"until": "8h", "kinds": ["question"], "reason": REASON}),
    "revoke_delegation": _on(M, lambda p: {"delegation": _delegation(p), "reason": REASON}),
    "rewind_project": _on(IDEA, {"to": "questions", "reason": REASON}),
    "change_settings": _on(IDEA, {"maturity": "pilot", "reason": REASON}),
    "choose_outputs": _on(M, lambda p: {"targets": _outputs(p)}),
    "set_modules": _on(M, lambda p: {"modules": _modules(p, "agentobs", on=False), "reason": REASON}),
    "enable_agent_sessions": _on(M, lambda p: {"modules": _modules(p, "agentobs"), "reason": REASON}),
    "choose_road": _on(M, lambda p: {"road": _road(p)}),
    "set_console_settings": _on(M, {"commands": {"test": "python -m pytest -q"}}),
    "hide_start_here": _on(A, {"hide": True}),
    "file_assessment_changes": _on(A, lambda p: {"findings": [_finding(p)]}),
    "cancel_assessment": _on(A, lambda p: _assessing(p)),
    "decide_alignment": _on(A, lambda p: {"items": [_alignment_item(p)], "verdict": "accept"}),
    "set_review_digest": _rihmasto({"off": True}),
    "settle_channel_proposal": _on(A, lambda p: {"message": _message(p), "verdict": "accept"}),
    "mark_dev_seen": _on(M, {}), "set_enforcement": _on(M, {"on": True, "reason": REASON}),
    "set_enforcement_repo": _on(M, {"repo": "example-org/loans"}),
    "set_runner": _rihmasto({"role": "builder", "runner": "gnomon", "reason": REASON}),
    "edit_automation": _rihmasto(lambda f: {"automation_id": _automation(f),
                                           "automation": {**_stored(f), "name": "Swept and renamed"}}),
    "map_agent_sessions": _on(A, lambda p: {"hub_project": _hub(p)}), "snapshot_agent_sessions": _on(A, {}),
    "revoke_embed": _rihmasto(lambda f: {"embed": _of("embeds", "embeds", "an embed")(f)}),
    "apply_cleanup": _rihmasto(lambda f: {"cleanup": _of("data_stores", "proposals", "a cleanup proposal")(f)}),
    "retire_demo_marker": _rihmasto(lambda f: _leftover_marker(f)),
    "settle_feedback": _rihmasto(lambda f: {"feedback_proposal": _of("feedback", "groups", "a feedback proposal")(f),
                                           "verdict": "approve"}),
    "approve_remedy": _rihmasto(lambda f: {"remedy": _of("immune", "remedies", "a remedy")(f)}),
    "retire_remedy": _rihmasto(lambda f: {"remedy": _of("immune", "remedies", "a remedy")(f), "reason": REASON}),
    "resolve_incident": _rihmasto(lambda f: {"incident": _of("incidents", "incidents", "an open incident",
                                                             state="open")(f), "how": "fixed"}),
    "prepare_fix": _rihmasto(lambda f: {"incident": _of("incidents", "incidents", "an open incident",
                                                        state="open")(f)}),
    "set_people_role": _rihmasto(lambda f: {"project": main_project(f).pid, "user": _user(f),
                                           "personas": ["developer"]}),
    "set_user_active": _rihmasto(lambda f: {"user": _user(f), "active": False}),
    "set_people_views": _rihmasto({"to": "developer"}),
    "set_posture": _on(M, {"posture": "regulated", "reason": REASON}),
}


def _draft(p: Any, words: str) -> dict[str, Any]:
    from kernel.automation_compose import compose

    out = compose(p.factory, words, project=p, model=None)
    if not out.get("ok"):
        raise NotPressed("nothing", f"an automation the rules read from words: {out.get('why')}")
    return out["draft"]


def _stored(f: Any) -> dict[str, Any]:
    from kernel.automations import get

    keep = ("name", "trigger", "guard", "action", "scope", "limits", "notify")
    return {k: v for k, v in get(f, _automation(f)).items() if k in keep}


def _detected(p: Any) -> str:
    from kernel.native_sources import proposals

    return _first(proposals(p).get("proposals"), "a source detected in its files", "key")


def _subfolder(p: Any) -> str:
    from kernel.ide_connect import folder_of

    where = folder_of(p)
    found = sorted(d for d in (where.iterdir() if where else []) if d.is_dir() and not d.name.startswith("."))
    return str(_first(found, "a folder inside its own"))


def _leftover_marker(f: Any) -> dict[str, Any]:
    from kernel import demo_home

    if demo_home.of(f):        # a demo home's marker is its own: only a leftover one, beside real projects, retires
        raise NotPressed("nothing", "a leftover demo marker (this home is still a demo)")
    return {}


def _checkpoint(p: Any) -> str:
    from kernel.track import checkpoints

    reached = [r for r in checkpoints(p).get("stages") or [] if r.get("reached")]
    return str(_first(reached, "a checkpoint on a stage it has reached", "stage"))


def _assessing(p: Any) -> dict[str, Any]:
    from kernel import progress
    from kernel.assess_progress import KIND

    if progress.live(progress.key_for(p, KIND)) is None:
        raise NotPressed("nothing", "an assessment running")
    return {}


def _outputs(p: Any) -> list[str]:
    from kernel.outputs import proposed_targets

    return proposed_targets(p) or ["report"]


def _road(p: Any) -> str:
    from kernel.roads import PavedRoads

    return _first(sorted(PavedRoads.load(p.factory).roads), "a paved road")


def _hub(p: Any) -> str:
    from kernel.agentobs.mapping import candidates

    return _first(candidates(p), "the agent hub's id for its folder")


def _user(f: Any) -> str:
    from kernel import team

    return _first([u for u in (team.read(f).get("users") or []) if u.get("name") != PERSON], "a team member")


TABLE.update(RECORDS)   # each read from its kernel reader (tools/write_sweep_records.py)
TABLE.update(MORE)      # and more of them (tools/write_sweep_more.py)
TABLE.update(ACTS)      # the Board, the Square, Try it, feedback, a graph view, sync (tools/write_sweep_acts.py)
TABLE.update(AREAS)     # the build areas of 2026-12-02 (tools/write_sweep_areas.py)
TABLE.update(__import__("write_sweep_swarm").SWARM)   # the swarm's rules and snoozes (tools/write_sweep_swarm.py)
# >>> agent-connect-hooks: pause, carry on, re-run a lane, endorse a held card, the quorum (FR-SWM2, FR-QRM1)
TABLE.update(__import__("write_sweep_connect").CONNECT)   # tools/write_sweep_connect.py
# <<< agent-connect-hooks

# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-XAG2, FR-RMN1, FR-SWM2)
TABLE.update(__import__("write_sweep_delivery").DELIVERY)   # inbox and pull tokens, into a session, again, reply
# <<< w5-agent-delivery-asks

# >>> w5-board: the Board's variants and the board kept outside git (FR-STA2, FR-XBD1; tools/write_sweep_board.py)
TABLE.update(__import__("write_sweep_board").BOARD)
# <<< w5-board
TABLE.update(__import__("write_sweep_context").CONTEXT)   # knowledge given to agents, findings filed, own requirements
TABLE.update(__import__("write_sweep_w5").W5)   # clean-up, folder map, store budget (tools/write_sweep_w5.py)
TABLE.update(__import__("write_sweep_health").HEALTH)   # Health's acts (FR-HLT2)
TABLE.update(__import__("write_sweep_signal_tools").SIGNAL_TOOLS)   # feedback chat, doorbells, Not here (SIG1)
TABLE.update(__import__("write_sweep_gft").GFT)   # governance, feedback and teams (tools/write_sweep_gft.py)
TABLE.update(__import__("write_sweep_w5").W5)   # the first notification channel (FR-NOT1, tools/write_sweep_w5.py)

# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU2)
TABLE.update(__import__("write_sweep_smc").SMC)   # tools/write_sweep_smc.py
# <<< smc
