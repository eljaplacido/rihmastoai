"""The build areas' parity rows (C18): how Ask Rihma does each new control, and each new signed command's route.

kernel/parity.py adds these to its own tables (``READS``, ``CHAT``, ``CLI_ROUTES``, ``CLI_WHY_NOT``; see its
docstring for what each holds), so tests/test_parity.py reads every area's controls and commands against the code
as it reads the rest. Each area writes only between its own two markers, for example::

    READS |= {"copy_card", "copy_history"}
    CHAT.update({"copy_read": ("op", "read_machine_copy")})
    CLI_ROUTES.update({"official-copy read": "post_copy_read"})

With every block empty, parity is what it was.
"""

from __future__ import annotations

READS: set[str] = set()
CHAT: dict[str, tuple[str, str]] = {}
CLI_ROUTES: dict[str, str] = {}
CLI_WHY_NOT: dict[str, str] = {}

# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
READS |= {"copy_card", "copy_check", "copy_history"}      # the card, a read-only check, the history
CHAT.update({"copy_read": ("op", "read_machine_copy"), "copy_set": ("op", "set_official_copy"),
             "adopt_machine": ("op", "adopt_from_machine")})      # kernel/machine_copy_chat.py
CLI_ROUTES.update({"official-copy set": "post_copy_set", "official-copy read": "post_copy_read"})
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
READS |= {"devlive_window", "devlive_pull", "devlive_intake_help", "devlive_token_copy", "devlive_probe_download"}
CHAT.update({"devlive_reading": ("op", "dev_reading_set"), "devlive_token_new": ("op", "dev_token_issue"),
             "devlive_token_revoke": ("op", "dev_token_revoke"), "devlive_folder": ("op", "dev_folder_map"),
             "devlive_forget": ("op", "dev_reading_forget"),
             "devlive_import": ("op", "dev_reading_import")})   # a reading pasted after "import this reading for …:"
CLI_ROUTES.update({"devlive reading": "post_devlive_reading", "devlive token-new": "post_devlive_token",
                   "devlive token-revoke": "post_devlive_token_revoke", "devlive import": "post_devlive_import",
                   "devlive map": "post_devlive_folder", "devlive forget": "post_devlive_forget"})
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
READS |= {"deploy_list", "deploy_changes", "deploy_suggest"}
CHAT.update({"deploy_follow": ("op", "follow_deployment"), "deploy_unfollow": ("op", "unfollow_deployment"),
             "deploy_check": ("op", "check_deployment")})
CLI_ROUTES.update({"deployments follow": "post_deployment", "deployments unfollow": "post_deployment_remove",
                   "deployments check": "post_deployment_check"})
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
_cloud = __import__("kernel.cloud_chat", fromlist=["PARITY"])     # the tables live in kernel/cloud_chat.py
READS |= _cloud.READS
CHAT.update(_cloud.PARITY)
CLI_ROUTES.update(_cloud.CLI_ROUTES)
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
READS |= {"insights_in"}
CHAT.update({"insights_in_feed_add": ("op", "add_insight_feed"), "insights_in_feed_read": ("op", "read_insight_feed"),
             "insights_in_feed_stop": ("op", "stop_insight_feed"),
             # a push token is never shown in chat: Ask Rihma adds the push feed and says where its token is made
             "insights_in_token": ("chat", "kernel.insight_import.chat:answer"),
             "insights_in_token_revoke": ("op", "revoke_insight_token"),
             "insights_in_accept": ("op", "accept_insights"),
             "insights_in_dismiss": ("op", "dismiss_insights"), "insights_in_paste": ("op", "paste_insights"),
             "insights_in_route": ("op", "route_insights")})
CLI_ROUTES.update({"insights-in add": "post_insight_feed", "insights-in read": "post_insight_feed_read",
                   "insights-in stop": "post_insight_feed_stop", "insights-in token": "post_insight_token",
                   "insights-in revoke": "post_insight_token_revoke", "insights-in import": "post_insights_paste",
                   "insights-in accept": "post_insights_accept", "insights-in dismiss": "post_insights_dismiss",
                   "insights-in route": "post_insights_route"})
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
READS |= {"agent_reviews_list", "agent_review_findings"}
CHAT.update({c: ("chat", "kernel.agent_review_chat:answer") for c in (
    "agent_review_start", "agent_review_from_change", "agent_review_report", "agent_review_accept",
    "agent_review_dismiss", "agent_review_withdraw")})
# "hand the security audit of the API to codex" hands a review to the agent; a review handed and silent is guided to
# its hand-off again (copy, reply link, the Console)
CHAT["agent_review_handoff"] = ("chat", "kernel.agent_review_chat:answer")
CLI_ROUTES.update({"agent-review start": "post_agent_review", "agent-review copy": "post_handoff",
                   "agent-review from-change": "post_agent_review_from_change",
                   "agent-review report": "post_agent_review_report", "agent-review accept": "post_agent_review_accept",
                   "agent-review dismiss": "post_agent_review_dismiss",
                   "agent-review withdraw": "post_agent_review_withdraw"})
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
READS |= {"conn_test", "conn_test_all"}   # a test writes nothing; Ask Rihma runs the same (kernel/conn_test_chat.py)
# <<< conn

# >>> swarmview: the swarm seen whole (FR-SWV1, FR-SWM2, FR-VIZ1-AC-3)
# The strip's filter, the graph and goal grouping, what a session knows, its usage, every agent across projects and
# the two layered flows only read (kernel/swarm_more_chat.py answers each, with Take me there). A standing rule, a
# batch and a snooze are proposed by rule (kernel/swarm_rules_chat.py) and signed on Confirm.
READS |= {"swarm_filter", "swarm_graph", "swarm_group_goal", "swarm_known", "swarm_usage", "swarm_across",
          "swarm_across_filter", "swarm_flow", "automations_flow"}
CHAT.update({"swarm_rule": ("op", "set_swarm_rule"), "swarm_batch": ("op", "swarm_batch"),
             "swarm_snooze": ("op", "swarm_batch"), "swarm_rule_remove": ("op", "remove_swarm_rule")})
# <<< swarmview

# >>> agent-connect-hooks: pause, resume, re-run, set up, connect any agent; held decisions (FR-SWM2, FR-QRM1)
READS |= {"swarm_setup", "swarm_matrix", "deo_verify_copy", "path_guard_enforced", "decision_held"}
CHAT.update({"swarm_pause": ("op", "hold_session"), "swarm_unpause": ("op", "resume_session"),
             "swarm_resume_headless": ("op", "resume_headless"), "swarm_rerun": ("op", "rerun_lane"),
             "swarm_connect_all": ("op", "apply_fixes"), "swarm_disconnect": ("op", "disconnect_connection"),
             "quorum_endorse": ("op", "endorse_card"),
             "quorum_set": ("op", "set_quorum")})      # kernel/swarm_ops_chat.py, kernel/governance_holds_chat.py
CLI_ROUTES.update({"swarm pause": "post_swarm_pause", "swarm unpause": "post_swarm_unpause",
                   "swarm resume": "post_swarm_resume", "swarm rerun": "post_swarm_rerun"})
# <<< agent-connect-hooks
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-SWM2, FR-HOF1, FR-XAG2, FR-RMN1)
READS |= {"handoff_tracker", "task_holder", "ask_inbox_poller",   # read: a hand-off's steps, who holds it, the file
          "ask_inbox_copy", "swarm_pull_token_copy"}   # a token just shown once, copied to the person's clipboard
CHAT.update({"handoff_session": ("op", "handoff_session"), "swarm_resend": ("op", "resend_nudge"),
             "swarm_reply": ("op", "reply_nudge"), "swarm_pull_token_new": ("op", "issue_pull_token"),
             "swarm_pull_token_revoke": ("op", "revoke_pull_token"), "ask_inbox_new": ("op", "issue_ask_inbox"),
             "ask_inbox_revoke": ("op", "revoke_ask_inbox")})
CLI_ROUTES.update({"agent-delivery handoff": "post_swarm_handoff", "agent-delivery resend": "post_swarm_resend",
                   "agent-delivery reply": "post_swarm_reply", "agent-delivery inbox-issue": "post_ask_inbox",
                   "agent-delivery inbox-revoke": "post_ask_inbox_revoke",
                   "agent-delivery pull-token-issue": "post_swarm_pull_token",
                   "agent-delivery pull-token-revoke": "post_swarm_pull_token_revoke"})
# <<< w5-agent-delivery-asks
# >>> w5-board: board variants, the external board in step, epics on the command line (FR-STA2, FR-XBD1, FR-S2-AC-7)
CLI_ROUTES.update({"epics accept": "post_epic_accept", "epics reopen": "post_epic_reopen",
                   "epics own-link": "post_epic_own_link"})
READS |= {"board_disciplines", "board_needs", "board_heartbeats", "board_handbooks",   # the discipline board
          "xb_state", "xb_preview", "extboard_model"}      # in step or N behind, the deltas, the board's data model
CHAT.update({"board_variant": ("op", "set_board_variant"), "xb_link": ("op", "link_external_board"),
             "xb_pull": ("op", "pull_external_board"), "xb_push": ("op", "push_external_board"),
             "xb_conflict": ("op", "resolve_board_conflict"), "extboard_import": ("op", "import_external_board"),
             "board_variant_platform": ("op", "set_board_variant_platform")})
__import__("kernel.parity_more", fromlist=["MCP"]).MCP.update({   # a board only a coding agent reaches (XBD1-AC-5)
    "rihma_board_read": ("read", "xb_state"), "rihma_board_outbox": ("read", "xb_preview"),
    "rihma_board_report": ("write", "post_board_pull")})
# <<< w5-board
# >>> pru: readiness, tab compare, evidence controls, understood, where it lives, Cynefin (FR-RDY1, FR-TAB1, FR-CYN1)
READS |= {"readiness", "tab_compare", "evidence_control", "itdata_detected", "understood_all", "understood_lens",
          "where_lives", "cynefin_card"}   # reads: Ask Rihma answers each by rule (kernel/assistant_chain_projects.py)
CHAT.update({"readiness_expect": ("op", "set_readiness_expectation"),
             "readiness_undo": ("op", "undo_readiness_expectation"),
             "cynefin_confirm": ("op", "confirm_cynefin")})
CLI_ROUTES.update({"readiness expect": "put_readiness_expectations", "readiness undo": "post_readiness_undo",
                   "cynefin confirm": "post_cynefin_confirm"})
# <<< pru
# >>> data-review-charts-walkthrough: data re-read and budgets, review since last look, charts' impact, area tours
# Now vs when you last looked and the stores against their budgets only read; a budget is set, signed, by rule
# (kernel/store_budgets_chat.py); a folder map is read again by its own operation; a clean-up is proposed by rule
# (kernel/data_chat.py disk_answer); a traced record's fix is said and proposed in "trace X" (FR-DAT2-AC-3);
# the area tours are walkthroughs (FR-WLK2-AC-3).
READS |= {"review_scorecard", "store_budgets", "context_health_role", "context_refresh", "chart_impact",
          "graph_compare", "swarm_drawer", "health_explain", "automations_map", "automations_trace"}
CHAT.update({"store_budget_set": ("op", "set_store_budget"), "data_reread": ("op", "reread_material"),
             "data_cleanup": ("op", "propose_cleanup"), "record_fix": ("chat", "kernel.data_chat:trail_answer"),
             "swarm_connect": ("op", "apply_fixes"), "health_mark_fixture": ("op", "mark_check_secret"),
             "health_confirm_real": ("op", "mark_check_secret")})
CHAT.update({f"walk_{n}": ("walk", n) for n in ("agents", "automations", "data", "health", "graph", "project",
                                                 "square")})
CLI_ROUTES.update({"data budget": "put_data_budgets", "data reread": "post_data_material_reread"})
# <<< data-review-charts-walkthrough
# >>> healthacts: Health's acts: exclusions, rotations, the CI repository, the timeline, one job (FR-HLT2)
READS |= {"health_timeline", "health_open_ide"}   # a chart; a link that opens a file on this computer
CHAT.update({"secret_exclude": ("op", "exclude_secret_path"),
             "secret_exclude_revoke": ("op", "revoke_secret_exclusion"), "ci_repo_set": ("op", "set_ci_repo"),
             "health_exclude_folder": ("op", "exclude_check_folder"),
             "health_run_all": ("op", "run_checks"), "health_run_cause": ("op", "run_checks"),
             "health_handoff": ("chat", "kernel.ask_do_verbs:answer")})   # "hand the secrets failure to Claude Code"
# <<< healthacts
# >>> square-signals-tools: signals collected by themselves, look again, move, flow; organisms (FR-SIG1, FR-NAT1)
READS |= {"signal_look_again", "square_flow", "organisms_card"}   # a look writes nothing; the flow and the table read
CHAT.update({"signal_telegram": ("op", "set_feedback_chat"), "signal_doorbell": ("op", "add_signal_doorbell"),
             "hook_source_add": ("op", "add_hook_source"), "hook_source_bind": ("op", "bind_hook_source"),
             "hook_source_remove": ("op", "remove_hook_source"), "signal_not_here": ("op", "dismiss_signal_find"),
             "signal_move": ("op", "mark_signal")})
CLI_ROUTES.update({"hooks add": "post_hook_source", "hooks bind": "post_hook_source_bind",
                   "hooks remove": "post_hook_source_remove"})   # IT's command line and the cockpit, the same
# <<< square-signals-tools
# >>> w5-gft: governance, feedback and teams (FR-TCL1, FR-FBL2, FR-GVA1, FR-CLR1, FR-RSH1, FR-ITR1)
_gft = __import__("kernel.gft_parity", fromlist=["CHAT"])     # the tables live in kernel/gft_parity.py
READS |= _gft.READS
CHAT.update(_gft.CHAT)
CLI_ROUTES.update(_gft.CLI_ROUTES)
# <<< w5-gft
# >>> insights-capacity: role lenses, judgement, the fix queue, attention, capacity (INS2, JDG1, FIX1, STA1, F1, QTA1)
READS |= {"judgement_card", "fix_queue", "project_attention", "capacity_panel"}   # each read by rule in Ask Rihma too
CHAT.update({"quorum_endorse": ("op", "endorse_card"), "playtest_report": ("op", "report_playtest_issue"),
             "capacity_mode": ("op", "set_capacity_mode"), "capacity_quota": ("op", "set_capacity_quota")})
CLI_ROUTES.update({"insights": "post_incidents_cause_resolve"})   # insights causes-resolve, signed (CO-7)
# <<< insights-capacity
# >>> w5-aia: the first notification channel (FR-NOT1); run output and traces, the links (FR-AUM1)
CHAT.update({"notify_setup": ("op", "add_channel"), "notify_test": ("op", "test_channel"),
             "notify_switch": ("op", "switch_to_channel")})
CLI_ROUTES.update({"relay subscribe": "post_notify_channel"})   # IT's command, now also a cockpit route
READS |= {"automations_trace_output", "automations_trace_github", "automations_trace_folder"}   # copy, open: reads
# <<< w5-aia
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
READS |= {"maintain_health", "maintain_effect", "claim_check", "canary_sequence", "model_versions_list"}
CHAT.update({"stage_maintain": ("op", "move_to_maintain"), "maintain_retire": ("op", "retire_project"),
             "incident_cause_hypothesis": ("op", "state_incident_cause"),
             "model_version_promote": ("op", "promote_model_version"),
             "model_version_rollback": ("op", "rollback_model_version"),
             "model_version_measure": ("op", "measure_model_version"), "model_drift_check": ("op", "check_model_drift"),
             "model_version_register": ("op", "register_model_version")})
CLI_ROUTES.update({"maintain enter": "post_maintain_enter", "maintain retire": "post_project_retire",
                   "model-version register": "post_model_version_register",
                   "model-version promote": "post_model_version_promote",
                   "model-version rollback": "post_model_version_rollback",
                   "model-version measure": "post_model_version_measure",
                   "model-version drift": "post_model_drift_check"})
# <<< smc
