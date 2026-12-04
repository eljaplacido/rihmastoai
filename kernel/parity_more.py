"""UI and chat parity, both directions (FR-SET1-AC-10..12): kernel/parity.py's tables, completed and closed.

Loaded by the last line of kernel/parity.py, which is near its size limit. Three additions:

- **Drawn controls** (AC-10): every ``data-control`` the cockpit draws in cockpit/static/*.js is on the map
  (cockpit/ui_map.json) and classified here: a read (an empty state, a link, the folder picker's moves), the chat
  path that does the same, or one of the closed reasons below.
- **Take me there, closed** (AC-11): a control whose act has a signed cockpit route is an Ask Rihma operation
  (kernel/parity_chat_ops.py, kernel/choices_chat.py), proposed from plain words by kernel/parity_chat.py. What stays
  "open" says one of ``CLOSED``'s reasons, word for word: a file to download, a secret on IT's machine, the person's
  own session, the clipboard or a link shown once, the guide's own record, the project's own code run on this
  machine, a deploy gate, or folder trust (the owner's act). tests/test_parity_open.py holds the set and a ceiling.
- **MCP** (AC-12): every tool of Rihma's MCP server (mcp/server.py, mcp/bridge_tools.py, mcp/act_tools.py) and what it
  mirrors: a read tool, the map's view or control it reads; a write tool, the cockpit route it writes through.
"""

from __future__ import annotations

from typing import Any

CLOSED = {
    "download": "a file to download onto the person's own machine: Take me there opens it",
    "it_secret": "IT's configuration, with a secret named on the server's machine: Take me there opens it",
    "local": "it runs in the person's own session on this machine: Take me there opens it",
    "clipboard": "the clipboard, or a link shown once, is the person's own, beside what it copies: Take me there "
                 "opens it",
    "guide": "the guide's own record, kept in the guided panel of Ask Rihma itself",
    "own_code": "it runs the project's own code on this machine after the person's yes, beside the stated command: Tak"
                "e "
                "me there opens it",
    "deploy": "a delivery or a publication is signed beside the environment's state and IT's deploy gate: Take me "
              "there opens it",
    "folders": "folder trust is the owner's act: a folder the cockpit may read is allowed beside the folder itself, by "
               "IT or the single operator: Take me there opens it",
}

DRAWN_READS = frozenset({
    "align_nothing", "assistant_cancel", "baseline_how", "nav_projects", "open_adopted", "open_unreadable",
    "pick_choose", "pick_hidden", "pick_list", "pick_up", "propose_profile", "scan_again"})

CHAT_MORE: dict[str, tuple[str, str]] = {
    # the drawn controls that act: the walk that does the same, or why they stay in place
    "scan_as_material": ("walk", "documents"), "np_start": ("walk", "new_idea"),
    **{c: ("open", CLOSED["folders"]) for c in ("allow_folder_add", "allow_folder_remove", "allow_root_yes",
                                                "pick_allow", "allow_root", "allow_folder")},
    "baseline_stated_yes": ("open", CLOSED["own_code"]), "baseline_stated": ("open", CLOSED["own_code"]),
    "sources_run": ("open", CLOSED["own_code"]),
    # what was only Take me there: now an operation, an action or a chat answer
    "autonomy": ("op", "set_autonomy"), "track_settings": ("op", "set_tracking"),
    "checkpoint_look": ("op", "look_checkpoint"), "autopilot_start": ("op", "start_autopilot"),
    "revoke_delegation": ("op", "revoke_delegation"), "choose_outputs": ("op", "choose_outputs"),
    "modules": ("op", "set_modules"), "revoke_embed": ("op", "revoke_embed"), "rewind_project": ("op", "rewind_projec"
                                                                                                       "t"),
    "go_ahead": ("action", "decide"), "build_without_waiting": ("op", "change_settings"),
    "posture": ("op", "set_posture"), "assessment_changes": ("op", "file_assessment_changes"),
    "runners_set": ("op", "set_runner"), "automations_edit": ("op", "edit_automation"),
    "align_decide": ("op", "decide_alignment"), "align_bulk": ("op", "decide_alignment"),
    "review_mark": ("op", "mark_reviewed"), "review_digest": ("op", "set_review_digest"),
    "choose_road": ("op", "choose_road"), "channel_settle": ("op", "settle_channel_proposal"),
    "agent_sessions_enable": ("op", "enable_agent_sessions"), "agent_sessions_map": ("op", "map_agent_sessions"),
    "agent_sessions_snapshot": ("op", "snapshot_agent_sessions"), "evals_make_change": ("op", "eval_finding_change"),
    "evals_roles_run": ("op", "run_role_evals"), "cancel_assessment": ("op", "cancel_assessment"),
    "dev_seen": ("op", "mark_dev_seen"), "data_apply": ("op", "apply_cleanup"), "enforcement_set": ("op", "set_enforce"
                                                                                                          "ment"),
    "enforcement_repo": ("op", "set_enforcement_repo"), "start_here_hide": ("op", "hide_start_here"),
    "console_settings": ("op", "set_console_settings"),
    "approve_feedback": ("op", "settle_feedback"), "approve_remedy": ("op", "approve_remedy"),
    "retire_remedy": ("op", "retire_remedy"), "resolve_incident": ("op", "resolve_incident"),
    "prepare_fix": ("op", "prepare_fix"), "open_pr": ("op", "open_fix_pr"),
    "people_role": ("op", "set_people_role"), "people_deactivate": ("op", "set_user_active"),
    "people_views": ("op", "set_people_views"), "people_keys": ("op", "fetch_idp_keys"),
    **{c: ("chat", "kernel.people_chat:answer") for c in ("people_mode", "people_add_user", "people_map_group",
                                                         "people_delegate_agent")},
    "sources_change": ("op", "map_source"), "graph_presets": ("chat", "kernel.graph_assist:open_answer"),
    "journey_do": ("chat", "kernel.journey_chat:next_answer"),
    # what stays in place, each for a closed reason
    "export_evidence": ("open", CLOSED["download"]),
    **{c: ("open", CLOSED["it_secret"]) for c in ("configure_gcp_road", "drive_connector", "agent_observability_settin"
                                                                                           "gs",
                                                  "hitl_channels", "people_idp")},
    **{c: ("open", CLOSED["local"]) for c in ("console_run", "console_gnomon", "console_stop", "console_terminal",
                                              "sources_import", "people_name")},
    **{c: ("open", CLOSED["deploy"]) for c in ("destinations_deliver", "destinations_promote", "destinations_publish")},
    **{c: ("open", CLOSED["guide"]) for c in ("journey_did", "journey_skip", "journey_stop")},
    **{c: ("open", CLOSED["clipboard"]) for c in ("ask_copy", "ask_link", "people_invite")},
}

# Rihma's MCP tools and what each mirrors: ("read", a view or control of the map) or ("write", a cockpit route).
MCP: dict[str, tuple[str, str]] = {
    "rihma_projects": ("read", "projects"), "rihma_project": ("read", "overview"), "rihma_waiting": ("read", "inbox"),
    "rihma_floor": ("read", "floor"), "rihma_timeline": ("read", "tasks"), "rihma_evidence": ("read", "evidence"),
    "rihma_assessment": ("read", "assessment"), "rihma_square": ("read", "square"), "rihma_track": ("read", "track"),
    "rihma_autopilot": ("read", "autopilot_stop"), "rihma_ask": ("read", "assistant"),
    "rihma_report_change": ("write", "post_change"), "rihma_comment": ("write", "post_comment"),
    "rihma_signal": ("write", "post_signal"),
    "rihma_next": ("read", "next_step"), "rihma_plan": ("read", "plan"), "rihma_questions": ("read", "answer"),
    "rihma_handoff": ("read", "handoff"), "rihma_feedback": ("read", "review_card"),
    "rihma_insights": ("read", "insights"), "rihma_alignment": ("read", "align"), "rihma_health": ("read", "checks"),
    "rihma_channel_read": ("read", "channel_panel"), "rihma_feedback_open": ("read", "fb_loop"),
    "rihma_action_status": ("read", "hitl_waiting"),
    "rihma_progress": ("write", "post_channel"), "rihma_propose_answer": ("write", "post_channel"),
    "rihma_request_gate": ("write", "post_channel"), "rihma_channel_post": ("write", "post_channel"),
    "rihma_ask_rihma": ("write", "post_channel"), "rihma_request_action": ("write", "post_channel"),
    "rihma_feedback_fixed": ("write", "post_feedback_loop_item"),
    "rihma_feedback_report": ("write", "post_feedback_loop"),
    "rihma_act": ("write", "assistant_ops.OPS"),   # an operation of MCP_OPS, through its own route (mcp/act_tools.py)
    # the build areas' tools (mcp/area_tools.py): official copies, development now, deployments, cloud agents,
    # insights from elsewhere, agent reviews and Test connection
    "rihma_machines": ("read", "machines_page"), "rihma_official_copy": ("read", "copy_card"),
    "rihma_read_official_copy": ("write", "post_copy_read"),
    "rihma_dev_now": ("read", "devlive_all"), "rihma_dev_machines": ("read", "devlive_all"),
    "rihma_dev_report": ("write", "post_devlive_import"),
    "rihma_where_running": ("read", "deploy_list"), "rihma_running_changes": ("read", "deploy_changes"),
    "rihma_running_follow": ("write", "post_deployment"), "rihma_running_check": ("write", "post_deployment_check"),
    "rihma_cloud_outputs": ("read", "cloud"), "rihma_cloud_waiting": ("read", "cloud_across"),
    "rihma_cloud_follow": ("write", "post_cloud_follow"),
    "rihma_insights_in": ("read", "insights_in"), "rihma_insight_offer": ("write", "post_insights_paste"),
    "rihma_reviews": ("read", "agent_reviews"), "rihma_review_report": ("write", "post_agent_review_report"),
    "rihma_connections": ("read", "conn_test_all"), "rihma_test_connection": ("read", "conn_test"),
}
# >>> pru: which project a folder is, where it lives, readiness (FR-WHR1-AC-7, FR-RDY1; mcp/where_tools.py)
MCP.update({"rihma_which_project": ("read", "where_lives"), "rihma_where": ("read", "where_lives"),
            "rihma_readiness": ("read", "readiness")})
# <<< pru
# >>> context-knowledge-graph: the Knowledge graph over MCP, read-only (mcp/graph_tools.py, FR-N3-AC-4)
MCP.update({"rihma_graph": ("read", "graph"), "rihma_graph_node": ("read", "graph_focus"),
            "rihma_graph_depends": ("read", "graph_focus")})
# <<< context-knowledge-graph

# The operations ``rihma_act`` may carry out (mcp/act_tools.py): an allow-list, so an operation added to
# kernel/assistant_ops.py is never reachable over MCP by default. Each reads, runs a check or a scan, builds, or
# files a proposal a person then decides. Never a decision, an answer, an approval, a settlement, a delegation, the
# autonomy, the enforcement, a person's access, a pause or stop, an archive or a removal: people make those.
MCP_OPS = frozenset({
    "set_tags", "enable_check", "run_check", "align_scan", "scan_project", "read_areas", "read_sources",
    "run_assessment", "run_assessment_now", "run_it_checks", "file_change", "file_assessment_changes",
    "file_agent_optimisation", "file_posture_suggestion", "eval_finding_change", "theme_to_change", "log_signal",
    "report_feedback", "ask_agent", "dry_run_automation", "build_outputs", "build_pack", "prepare_fix",
    "snapshot_agent_sessions"})


def extend(ns: dict[str, Any]) -> None:
    """Fold these into kernel/parity.py's tables (``ns``: its globals)."""
    ns["READS"] = ns["READS"] | DRAWN_READS
    ns["CHAT"].update(CHAT_MORE)
