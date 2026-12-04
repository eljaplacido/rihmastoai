"""Wave-5 control-to-page mappings, merged into kernel/control_pages.py ``CONTROL_PAGES``."""

from __future__ import annotations

W5: dict[str, tuple[str | None, str | None]] = {}

# >>> swarmview: the swarm seen whole, per project and across projects (FR-SWV1, FR-SWM2, FR-VIZ1-AC-3)
W5.update({c: ("swarm", None) for c in (
    "swarm_filter", "swarm_graph", "swarm_group_goal", "swarm_rule", "swarm_rule_remove",
    "swarm_batch", "swarm_snooze", "swarm_known", "swarm_usage", "swarm_flow")})
W5.update({"swarm_across": (None, "agents_all"), "swarm_across_filter": (None, "agents_all"),
           "automations_flow": ("automations", "automations_all")})
# <<< swarmview
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-SWM2, FR-HOF1, FR-XAG2, FR-RMN1)
W5.update({"handoff_tracker": ("tasks", None), "task_holder": ("tasks", None),   # tasklive.js, handoff_here
           "handoff_session": ("swarm", None), "swarm_resend": ("swarm", None),
           "swarm_reply": ("swarm", None)})   # handoff_session.js, swarm_track.js
W5.update({c: ("swarm", "settings") for c in (   # swarm_remote.js: the Swarm, and Settings > Machines
    "swarm_pull_token_new", "swarm_pull_token_revoke", "swarm_pull_token_copy")})
W5.update({c: ("agents", "settings") for c in (   # ask_inbox.js: the Asks card, and Settings > Machines
    "ask_inbox_new", "ask_inbox_copy", "ask_inbox_revoke", "ask_inbox_poller")})
# <<< w5-agent-delivery-asks
# >>> pru: readiness, tab compare, evidence controls, understood, where it lives, Cynefin (FR-RDY1, FR-TAB1, FR-CYN1)
W5.update({"readiness": ("overview", "projects"), "readiness_expect": ("overview", "projects"),
           "readiness_undo": ("overview", "projects"), "tab_compare": ("questions", None),
           "evidence_control": ("evidence", None), "itdata_detected": ("itdata", None),
           "understood_all": (None, "projects"), "understood_lens": ("overview", None),
           "where_lives": ("overview", None), "cynefin_card": ("overview", None),
           "cynefin_confirm": ("overview", None)})
# <<< pru
# >>> context-knowledge-graph: knowledge given to agents, findings filed, capture, own requirements, the map (w5)
W5.update({c: ("context", None) for c in (   # context_knowledge.js, capture.js (FR-CTX1-AC-9, FR-CAP1)
    "context_knowledge_add", "context_knowledge_retire", "context_knowledge_check", "capture_checklist",
    "capture_next")})
W5.update({"context_findings_file": ("context", "data_all"),   # context_findings.js (FR-CTX1-AC-10)
           "own_reqs": ("align", None), "own_reqs_import": ("align", None),   # own_reqs.js (FR-SRC1)
           "graph_select": ("graph", "graph_all")})   # graph_lasso.js (FR-GRV2-AC-9)
# <<< context-knowledge-graph
# >>> data-review-charts-walkthrough: data re-read and budgets, review since last look, charts' impact, area tours
W5.update({"review_scorecard": ("review", "review_all"), "store_budgets": (None, "data_all"),
           "store_budget_set": (None, "data_all"), "data_reread": ("context", "data_all"),
           "record_fix": ("context", "data_all"), "context_health_role": (None, "data_all"),
           "context_refresh": (None, "data_all"), "chart_impact": (None, "home"),
           "graph_compare": (None, "graph_all")})
W5.update({f"walk_{n}": (None, None) for n in ("agents", "automations", "data", "health", "graph",
                                               "project", "square")})   # the area tours (FR-WLK2-AC-3)
W5.update({
    "swarm_connect": ("swarm", "agents_all"), "swarm_drawer": ("swarm", None),
    "health_explain": ("checks", "health_all"), "health_mark_fixture": ("checks", "health_all"),
    "health_confirm_real": ("checks", "health_all"),
    "automations_map": ("automations", "automations_all"),
    "automations_trace": ("automations", "automations_all"),
})
# <<< data-review-charts-walkthrough
# >>> healthacts: Health's acts: exclusions, rotations, the CI repository, the timeline, one job (FR-HLT2)
W5.update({c: ("checks", "health_all") for c in (     # the Explain drawer, in both places
    "secret_exclude", "secret_exclude_revoke", "ci_repo_set", "health_exclude_folder", "health_open_ide",
    "health_handoff", "health_run_cause")})
W5.update({"health_timeline": ("checks", "health_all"),   # the project's chart; the map's sparklines
           "health_run_all": ("checks", "health_all")})
# <<< healthacts
# >>> square-signals-tools: signals collected by themselves, look again, move, flow; organisms (FR-SIG1, FR-NAT1)
W5.update({c: (None, "square") for c in (   # the Square (square_signals.js, square_signal_tools.js)
    "signal_telegram", "signal_doorbell", "signal_look_again", "signal_not_here", "signal_move", "square_flow")})
W5.update({c: (None, "connections") for c in (   # Webhook sources (feedback_sources.js)
    "hook_source_add", "hook_source_bind", "hook_source_remove")})
W5["organisms_card"] = (None, "settings")   # Inspired by nature (organisms.js)
# <<< square-signals-tools
# >>> insights-capacity: role lenses, judgement, the fix queue, attention, capacity (INS2, JDG1, FIX1, STA1, F1, QTA1)
W5.update({"judgement_card": ("insights", "insights_all"), "fix_queue": ("insights", "insights_all"),
           "quorum_endorse": ("inbox", "inbox_all"), "playtest_report": ("insights", None),
           "project_attention": (None, "projects"), "capacity_panel": ("agentops", "agentops_all"),
           "capacity_mode": ("agentops", "agentops_all"), "capacity_quota": ("agentops", "agentops_all")})
# <<< insights-capacity
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
W5.update({c: ("maintain", None) for c in (   # cockpit/static/maintain.js (FR-STG8, FR-CAU1, FR-CAU2)
    "maintain_health", "stage_maintain", "maintain_retire", "maintain_effect", "claim_check",
    "incident_cause_hypothesis")})
W5["canary_sequence"] = ("destinations", None)          # cockpit/static/deployments.js (FR-CAU2)
W5.update({c: ("model_versions", None) for c in (       # cockpit/static/model_versions.js (FR-MLO1)
    "model_versions_list", "model_version_register", "model_version_promote", "model_version_rollback",
    "model_version_measure", "model_drift_check")})
# <<< smc
# >>> w5-other: wave-5 controls from notify, automations trace, feedback, gft, board, scan, swarm-connect
W5.update({c: ("automations", "settings") for c in ("notify_setup", "notify_test", "notify_switch")})
W5.update({c: ("automations", "automations_all") for c in (
    "automations_trace_output", "automations_trace_github", "automations_trace_folder")})
W5.update({c: (None, "square") for c in ("fbl_works", "fbl_close", "fbl_reopen_closed", "fbl_select", "fbl_batch")})
W5.update({"as_risk_cell": ("assessment", None), "deploy_rail_stop": ("destinations", None),
           "telegram_reply_accept": ("loop", None),
           "research_run": ("insights", "insights_all"), "research_schedule": ("insights", "insights_all"),
           "research_sources": (None, "insights_all"), "view_clarity": (None, "insights_all")})
W5.update({c: ("board", None) for c in (
    "board_variant", "board_disciplines", "board_needs", "board_heartbeats", "board_handbooks",
    "xb_link", "xb_pull", "xb_push", "xb_conflict", "xb_state", "xb_preview",
    "board_questions_open", "board_updates_open", "board_since", "board_since_window", "board_prs")})
W5["board_variant_platform"] = ("board", "settings")
W5.update({c: ("overview", None) for c in (
    "extboard_model", "extboard_import", "ps_owners", "ps_decisions", "ps_contracts", "ps_agent",
    "scan_missing_starter", "scan_missing_file", "readiness_fix", "scan_accept")})
W5.update({c: ("swarm", None) for c in (
    "swarm_pause", "swarm_unpause", "swarm_resume_headless", "swarm_rerun", "swarm_setup", "swarm_disconnect")})
W5.update({"swarm_connect_all": (None, "agents_all"), "swarm_matrix": (None, "agents_all"),
           "decision_held": ("inbox", None),
           "deo_verify_copy": ("destinations", None), "quorum_set": ("destinations", None),
           "path_guard_enforced": ("destinations", None)})
# <<< w5-other
