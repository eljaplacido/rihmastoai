"""The write sweep's arguments (tools/write_sweep.py, FR-SWP1): for every Ask Rihma operation, real arguments read from
the copy's own records, or why it is not pressed.

An operation is pressed on one of the copy's projects: ``main`` (one with code: built or adopted), ``idea`` (one still
in its idea), ``spare`` (the one the sweep archives, restores and removes last) or Rihmasto itself. Operations that make
a record come before those that act on one (an automation is added before it is paused), and the ones that take a
project away come last.

"Not pressed" says one of ``WHY``'s reasons, word for word, then what is missing: tests/test_write_sweep.py holds the
set, so a new reason is a decision, never drift. The arguments op by op are tools/write_sweep_table.py.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

PERSON = "Sweep Tester"

WHY = {
    "nothing": "nothing to act on",
    "outside": "reaches outside this machine (a network service, a code host or an identity provider)",
    "machine": "runs a program of this machine outside the copy (an IDE, a model, Gnomon)",
    "folder": "the project's folder is outside the copy",
}


class ResolverFailed(Exception):
    """A resolver failed while reading the copy: reported as failed, never as nothing to act on."""


class NotPressed(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{WHY[reason]}: {detail}" if detail else WHY[reason])


# The personas tried first for an operation (else the sweep tries the usual ones in turn).
PERSONA: dict[str, tuple[str, ...]] = {
    "set_people_role": ("it",), "set_user_active": ("it",), "set_people_views": ("it",),
    "change_settings": ("product_owner",), "rewind_project": ("product_owner",), "set_posture": ("product_owner",),
    "choose_outputs": ("product_owner",), "hitl_answer": ("business_owner",), "settle_feedback": ("it",),
    "set_feedback_chat": ("it",), "add_signal_doorbell": ("it",), "add_hook_source": ("it",),
    "bind_hook_source": ("it",), "remove_hook_source": ("it",),
    "disable_connection": ("it",), "disconnect_connection": ("it",),
    "set_research_sources": ("it",),
    "disable_connection": ("it",), "disconnect_connection": ("it",),
}

# Words Ask Rihma is asked first, besides the control's own (its synonyms and label): {key} is the argument pressed.
SAID: dict[str, tuple[str, ...]] = {
    "set_autonomy": ("set autonomy to {level}",), "set_posture": ("use the {posture} posture because {reason}",),
    "change_settings": ("set maturity to {maturity}",), "mark_dev_seen": ("mark the dev briefing read",),
    "look_checkpoint": ("I have looked at the checkpoint of stage {stage}",),
    "start_autopilot": ("start the autopilot for 8 hours",), "rewind_project": ("rewind it to {to} because {reason}",),
    "choose_road": ("use the {road} road",), "decide_alignment": ("accept all open alignment items",),
    "set_review_digest": ("turn on the morning digest",),
    "set_enforcement_repo": ("read the repository {repo} for enforcement",),
    "set_runner": ("use {runner} as the {role} runner",),
    "map_agent_sessions": ("map this project to the agent hub's project {hub_project}",),
    "revoke_embed": ("revoke embed {embed}",), "hide_start_here": ("hide start here",),
    "set_console_settings": ("the test command is python -m pytest -q",), "set_tracking": ("set a budget of 100 EUR",),
    "cancel_assessment": ("cancel the assessment",), "enable_agent_sessions": ("turn on agent sessions",),
    "choose_outputs": ("choose the proposed outputs",), "edit_automation": ("edit {automation_id} so it runs at 07:0"
                                                                            "0",),
}

# The GET that reads what a write changed, where the nearest shorter path does not.
READBACK: dict[str, str] = {}

# The API each view of the map reads, where it is not /api/<view> or /api/projects/{pid}/<view>.
VIEW_API: dict[str, str] = {
    "home": "/api/dashboard", "settings": "/api/modules", "overview": "/api/projects/{pid}",
    "questions": "/api/projects/{pid}", "assumptions": "/api/projects/{pid}", "spec": "/api/projects/{pid}",
    "releases": "/api/projects/{pid}", "changes": "/api/projects/{pid}", "ledger": "/api/projects/{pid}/ledger/recent",
    "health_all": "/api/dashboard", "align": "/api/projects/{pid}/repo-alignment",
    "insights": "/api/insights?project={pid}", "aitools": "/api/projects/{pid}/ai-tools",
    "itdata": "/api/projects/{pid}/it-data", "connections": "/api/connect",
    "gnomon_posture": "/api/projects/{pid}/gnomon-posture", "agent_sessions": "/api/projects/{pid}/agent-sessions",
    "inbox_all": "/api/inbox?persona=developer", "inbox": "/api/projects/{pid}/inbox?persona=developer",
    "context": "/api/projects/{pid}/context?persona=developer", "agentops_all": "/api/agent-ops",
    "agentops": "/api/projects/{pid}/agent-ops",
    "board": "/api/projects/{pid}/board/organic", "trace": "/api/projects/{pid}/dev/trace", "loop": "/api/feedback/loo"
                                                                                                    "p",
    "share": "/api/observe", "vocabulary": "/api/vocabulary", "map": "/api/projects/{pid}/mycelium",
    "priorities": "/api/projects/{pid}/matrix", "agent_reviews": "/api/projects/{pid}/agent-reviews",
}
VIEW_API["model_versions"] = "/api/projects/{pid}/model-versions"   # the model register (FR-MLO1)

# Writes that record nothing by design, and why: the sweep does not ask them for a ledger record.
UNRECORDED = {"observe_presence": "where the sharer is now, kept in memory beside the share link (FR-SHR2)",
              "dry_run_automation": "a dry run says what the automation would do and changes nothing",
              "save_graph_view": "a saved graph view is the person's own preference, kept outside every ledger",
              "save_board_prefs": "the Board's lane choices are the person's own, kept outside every ledger"}
# An answer that says the write found nothing to do by the time it came (key, value): not pressed, with its why.
MOOT = {"cancel_assessment": ("cancelled", False)}

# Pressed after the rest, before LAST: they undo or end what the others act on.
LATE = ("enable_agent_sessions", "dry_run_automation", "run_automation", "edit_automation", "pause_automation",
        "resume_automation", "remove_automation", "disable_check", "observe_revoke", "hitl_revoke", "withdraw_nudge",
        "stop_source", "remove_part", "stop_signal_source", "revoke_delegation", "cancel_assessment",
        "disable_connection", "disconnect_connection",
        "reopen_epic", "dismiss_fixes",   # after accept_epic; a suggestion dismissed after the rest acted on it
        "unmove_board_card", "restore_scan_proposal")   # after the card moved and the scan's proposals dismissed
# Pressed last, in this order: they take a project away.
LAST = ("archive_project", "restore_project", "remove_project",
        "retire_project")   # a project in service retired: archived, so after every other act on it (FR-STG8)
# Made before what acts on them.
FIRST = ("set_tracking", "add_automation", "create_epic", "hitl_ask", "hitl_link", "observe_link", "log_signal",
         "ask_agent",
         "start_autopilot", "enable_check", "choose_outputs", "run_assessment", "set_modules", "map_source",
         "add_part", "nudge_agent", "report_feedback",
         "dismiss_project_group",   # on one member, so the group is still offered for join_project_group on another
         "mark_theme_noise", "unmark_theme_noise",   # a theme marked noise and counted again, before its change
         "paste_insights")   # insights pasted in before they are accepted and dismissed
NOT_HERE = {
    "ide_connect": "machine", "use_local_model": "machine", "run_role_evals": "machine", "sync_upstream": "outside",
    "test_connection": "outside", "check_integrations": "outside", "fetch_idp_keys": "outside",
    "open_fix_pr": "outside",
    "test_model": "outside",   # a tiny prompt to the role's model endpoint (FR-MDL1)
    "check_destinations": "outside",   # it probes the deployed service's /health and its cloud's jobs
    # the build areas of 2026-12-02: the official copy read and a project adopted over ssh, a deployment read at its
    # address (or by its readers on GitHub or over ssh), what cloud agents did read from the code host and a reply
    # posted on their pull request
    "read_machine_copy": "outside", "adopt_from_machine": "outside", "check_deployment": "outside",
    "follow_cloud_agents": "outside", "reply_cloud_output": "outside",
    "test_channel": "outside",   # a test notice sent to the channel's receiver (FR-NOT1)
}
# >>> agent-connect-hooks: resuming a session headless runs the coding agent's own program here (FR-SWM2-AC-13)
NOT_HERE["resume_headless"] = "machine"
PERSONA["set_quorum"] = ("business_owner",)    # kernel/quorum.py SETTERS (FR-QRM1)
# <<< agent-connect-hooks


def prepare(factory: Any) -> list[str]:
    """Every module on, on every project of the copy, so every operation has its place; signed like any write."""
    from kernel import modules

    every = list(modules.MODULES)
    done = []
    for project in _projects(factory):
        modules.set_modules(project, person=PERSON, persona="it", enable=every,
                            reason="the write sweep: every module on in the copy")
        done.append(project.pid)
    return done


def order(ops: Iterable[str]) -> list[str]:
    ops = list(ops)
    rest = [o for o in ops if o not in FIRST and o not in LATE and o not in LAST]
    return [o for o in (*FIRST, *rest, *LATE, *LAST) if o in ops]


# -- the projects ------------------------------------------------------------------------------------------

def _projects(factory: Any) -> list[Any]:
    return [p for p in factory.projects() if p.pid != "_factory" and not p.meta.get("archived")]


def _has_code(project: Any) -> bool:
    from kernel.ide_connect import folder_of

    return folder_of(project) is not None or project.path("repo.git").exists()


def main_project(factory: Any) -> Any:
    """A project with code, built ones first; else the first project; None in an empty home."""
    found = _projects(factory)
    with_code = [p for p in found if _has_code(p)]
    built = [p for p in with_code if p.meta.get("source_kind") != "adopted"]
    return (built or with_code or found or [None])[0]


def adopted_project(factory: Any) -> Any:
    found = next((p for p in _projects(factory) if p.meta.get("source_kind") == "adopted"), None)
    return found or main_project(factory)


def idea_project(factory: Any) -> Any:
    main = main_project(factory)
    return next((p for p in _projects(factory) if p is not main and not _has_code(p)), None) or main


def spare_project(factory: Any) -> Any:
    keep = {getattr(main_project(factory), "pid", None), getattr(adopted_project(factory), "pid", None),
            getattr(idea_project(factory), "pid", None)}
    left = sorted((p for p in factory.projects(archived=True) if p.pid != "_factory" and p.pid not in keep),
                  key=lambda p: p.pid)
    return left[0] if left else None


def _inside_copy(project: Any) -> bool:
    from kernel.ide_connect import folder_of

    where = folder_of(project)
    if where is None:
        return True
    try:
        where.resolve().relative_to(project.factory.home.resolve())
        return True
    except ValueError:
        return False


def _first(rows: Iterable[Any], what: str, key: str = "id") -> Any:
    for row in rows or []:
        value = row.get(key) if isinstance(row, dict) else row
        if value:
            return value
    raise NotPressed("nothing", what)


def resolve(factory: Any, op: str) -> tuple[str | None, dict[str, Any]]:
    """The project id (None: Rihmasto-wide) and the arguments to press ``op`` with; NotPressed says why not."""
    if op in NOT_HERE:
        raise NotPressed(NOT_HERE[op], op)
    from write_sweep_table import (
        TABLE,  # the resolvers, op by op (they read the projects chosen here)
    )

    found = TABLE.get(op)
    if found is None:
        raise NotPressed("nothing", f"the sweep has no arguments for {op} yet")
    try:
        project, args = found(factory)
    except NotPressed:
        raise
    except Exception as exc:  # noqa: BLE001 - the resolver's own failure is the sweep's finding, never "nothing"
        raise ResolverFailed(f"resolver {type(exc).__name__}: {exc}") from None
    return (project.pid if project is not None else None), args
