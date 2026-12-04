"""Where each control of the cockpit's map is (cockpit/ui_map.json): the project view it is on, and the page it
is on outside a project. kernel/assistant_rules.py ``ui_map`` adds both to each control, and Take me there opens
that page, then highlights the control. Each part of the cockpit adds its controls in its own block below.
"""

from __future__ import annotations

# Where each control of the map is: the project view it is on, and the page it is on outside a project.
# (None, None) is the shell, on every page. Take me there opens that page, then highlights the control.
CONTROL_PAGES: dict[str, tuple[str | None, str | None]] = {
    "persona": (None, None), "lens": (None, None), "palette": (None, None), "assistant": (None, None),
    "theme": (None, None), "density": (None, None), "new_project": (None, "projects"),
    "adopt_project": (None, "projects"), "scan_source": (None, "projects"), "confidential": (None, "projects"),
    "customize": (None, "home"),
    "pause": ("overview", None), "resume": ("overview", None), "autonomy": ("overview", None),
    "answer": ("questions", "inbox_all"), "assume": ("questions", None), "decide": ("inbox", "inbox_all"),
    "report": ("changes", None), "comment": ("spec", None), "log_signal": (None, "square"),
    "validate_concept": (None, "square"), "export_evidence": ("evidence", None), "build_pack": ("releases", None),
    "create_embed": (None, "settings"), "intake_summary": ("questions", None),
    "track_pill": ("overview", None), "track_settings": ("track", None),
    "checkpoint_look": ("track", None), "autopilot_start": ("track", None), "autopilot_stop": ("track", None),
    "revoke_delegation": ("track", None),
    "choose_outputs": ("outputs", None), "build_output": ("outputs", None),
    "build_outputs": ("outputs", None), "download_output": ("outputs", None), "modules": (None, "settings"),
    "revoke_embed": (None, "settings"),
    "project_settings": ("overview", None), "rewind_project": ("overview", None), "add_material": ("overview", None),
    "next_step": ("overview", None), "go_ahead": ("overview", None), "build_without_waiting": ("overview", "projects"),
    "shape_open": (None, "home"), "shape_start": (None, "shape"),
    "shape_say": (None, "shape"), "shape_attach": (None, "shape"), "shape_draft": (None, "shape"),
    "shape_create": (None, "shape"), "models_open": (None, "settings"), "models_set": (None, "models"),
    "models_test": (None, "models"), "models_remove": (None, "models"), "models_preset": (None, "models"),
    "models_private": (None, "models"), "models_use_claude": (None, "models"), "models_use_codex": (None, "models"),
    "models_use_opencode": (None, "models"), "posture": ("overview", None), "run_assessment": ("assessment", None),
    "assessment_changes": ("assessment", None), "capability_faces": ("releases", None), "access": (None, None),
    "ai_tools": ("overview", None), "ide_setup": ("overview", None), "ide_section": ("overview", None),
    "ide_connect": ("overview", None), "parts": ("overview", None), "parts_remove": ("overview", None),
    "fb_loop": (None, "feedback"), "fbl_take": (None, "feedback"), "fbl_fixed": (None, "feedback"),
    "fbl_confirm": (None, "feedback"), "fbl_wont": (None, "feedback"),
    "integrations": ("plan", None), "runners_open": (None, "settings"), "runners_check": (None, "runners"),
    "runners_set": (None, "runners"), "runners_decide": (None, "runners"), "project_runner": ("overview", None),
    "automations_open": (None, "home"),
    "automations_new": ("automations", "automations_all"), "automations_template": ("automations", "automations_all"),
    "automations_save": ("automations", "automations_all"), "automations_run": ("automations", "automations_all"),
    "automations_dry_run": ("automations", "automations_all"), "automations_pause": ("automations", "automations_all"),
    "automations_resume": ("automations", "automations_all"), "automations_edit": ("automations", "automations_all"),
    "automations_remove": ("automations", "automations_all"), "automations_tags": ("automations", None),
    # real projects of every shape (FR-RPJ1): the scan step's choices, Settings' folders, an adopted project's page
    "scan_cancel": (None, "projects"), "allow_root": (None, "projects"), "adopt_again": (None, "projects"),
    "adopt_take": (None, "projects"), "adopt_workspace": (None, "projects"), "use_local_model": (None, "projects"),
    "scan_track": (None, "projects"), "adopt_usage": (None, "projects"), "allow_folder": (None, "settings"),
    "kind_not_chosen": ("overview", None), "adopted_state": ("overview", None), "watch_setup": ("overview", None),
    "baseline_stated": ("overview", None), "project_areas": ("overview", None)}
# Walkthroughs (FR-WLK1): the button on Home's header, and each walkthrough in the Ask Rihma panel (the shell).
CONTROL_PAGES.update({"walkthroughs": (None, "home"), "walk_plug_in": (None, None), "walk_new_idea": (None, None),
                      "walk_documents": (None, None), "walk_model": (None, None), "walk_tour": (None, None)})
# The console and Health (cockpit/static/console.js, cockpit/static/health.js; FR-CON1, FR-CHK1).
CONTROL_PAGES.update({
    "console_run": ("console", None), "console_gnomon": ("console", None), "console_stop": ("console", None),
    "console_terminal": ("console", None), "console_settings": ("console", None),
    "health_run": ("checks", None), "health_enable": ("checks", None), "health_disable": ("checks", None),
    "health_enable_all": (None, "health_all"),
    # Pause and Resume keep a check's settings (FR-CHK1): on Health, and on what runs where; a runner label's machine
    "checks_pause": ("checks", "automations_all"), "checks_resume": ("checks", "automations_all"),
    "automations_runner_confirm": ("automations", "automations_all")})
# Alignment with a repository's own specs and tests (cockpit/static/alignment.js, FR-ALN1).
CONTROL_PAGES.update({"align_scan": ("align", None), "align_decide": ("align", None), "align_bulk": ("align", None),
                      "align_suggestions": ("align", None)})
# Its origins, impact and triage (cockpit/static/alignment_triage.js, FR-ORG1).
CONTROL_PAGES.update({"align_triage": ("align", None)})
# Insights (cockpit/static/insights.js, FR-INS1): the page across projects and a project's tab.
CONTROL_PAGES.update({"insights_dimension": ("insights", "insights_all"),
                      "insights_window": ("insights", "insights_all"), "insights_scope": (None, "insights_all"),
                      "insights_export": ("insights", "insights_all"), "insights_pin": (None, "insights_all")})
# The Knowledge graph (cockpit/static/graph.js, FR-GRV1): a project's tab and the page across projects.
CONTROL_PAGES.update({"graph_filters": ("graph", "graph_all"), "graph_mode": ("graph", "graph_all"),
                      "graph_focus": ("graph", "graph_all"), "graph_presets": ("graph", "graph_all"),
                      "graph_pin": ("graph", "graph_all")})
# Since you last looked (FR-REV1, cockpit/static/review.js).
CONTROL_PAGES.update({"review_card": (None, "home"), "mark_all_reviewed": ("review", "review_all"),
                      "review_mark": ("review", "review_all"), "review_digest": (None, "review_all")})
# The paved roads and the Google Drive connector (kernel/road_settings.py, cockpit/static/roads.js).
CONTROL_PAGES.update({"paved_roads": (None, "settings"), "configure_gcp_road": (None, "settings"),
                      "choose_road": ("releases", None), "drive_connector": (None, "settings")})
# Goal help, the hand-off and the agent channel (cockpit/static/goal.js, agents.js; FR-CPL1, FR-BRG1, FR-CHN1).
CONTROL_PAGES.update({
    "handoff": ("overview", None), "channel_panel": ("overview", None), "agents_strip": ("overview", None),
    "channel_post": ("agents", None), "channel_pause": ("agents", None), "channel_settle": ("agents", None),
    "channel_trace": ("agents", None), "goal_plan": (None, None), "agent_activity": (None, "agents_all")})
# The data and context layer (cockpit/static/context.js; FR-CTX1): the project's Context view and the Data page.
CONTROL_PAGES.update({"context_pack": ("context", None), "context_audit": ("context", None),
                      "context_health": (None, "data_all"), "data_cleanup": (None, "data_all"),
                      "data_demo_retire": (None, "data_all"),
                      "data_apply": (None, "data_all")})
# Where the capability goes (cockpit/static/destinations.js, FR-DST1): the Destinations tab and the overview's card.
CONTROL_PAGES.update({
    "destinations_map": ("destinations", None), "destinations_where": ("overview", None),
    "destinations_deliver": ("destinations", None), "destinations_promote": ("destinations", None),
    "destinations_publish": ("destinations", None), "destinations_check": ("destinations", None),
    "destinations_investigate": ("destinations", None)})
# Integrations and data, IT's view (cockpit/static/itdata.js, FR-ITD1): a project's view and the platform's page.
CONTROL_PAGES.update({
    "itdata_map": ("itdata", "connections"), "itdata_flow": ("itdata", None), "itdata_stores": (None, "connections"),
    "itdata_check": ("itdata", "connections"), "itdata_disable": ("itdata", "connections"),
    "itdata_rotate": ("itdata", "connections")})
# What IT checks (cockpit/static/itops.js, FR-ITO1): a project's view; the defaults on Integrations and data.
CONTROL_PAGES.update({
    "itops_set": ("itops", None), "itops_apply": ("itops", None), "itops_run": ("itops", None),
    "itops_override": ("itops", None), "itops_types": ("itops", None), "itops_assess": ("itops", None),
    "itops_defaults": (None, "connections"), "itops_default_change": (None, "connections"),
    "itops_evalsets": ("itops", "agentops_all"), "itops_evalset": ("itops", None)})
# Set up this project, the automations' suggestions and Describe it, archive and remove (FR-SET1, setup.js).
CONTROL_PAGES.update({
    "setup_checklist": ("overview", None), "setup_do": ("overview", None),
    "automations_suggest": ("automations", "automations_all"),
    "automations_suggest_accept": ("automations", "automations_all"),
    "automations_suggest_dismiss": ("automations", "automations_all"),
    "automations_describe": ("automations", "automations_all"), "archive_project": ("overview", None),
    "archived_projects": (None, "projects"), "restore_project": (None, "projects"),
    "remove_project": (None, "projects")})

# Controls from the stable line merged in (assessment priorities, jobs, the Inbox's batches, understanding, live
# progress, the folder picker, guided journeys, capsules and scope): where each one is.
CONTROL_PAGES.update({
    'assessment_ask': ('assessment', None),
    'job_ask': (None, 'jobs'),
    'inbox_batch_decide': ('inbox', None),
    'inbox_batch_assume': ('inbox', None),
    'understood_correct': ('overview', None),
    'assessment_progress': ('assessment', None),
    'cancel_assessment': ('assessment', None),
    'assessment_progress_card': ('overview', None),
    'scan_progress': (None, 'projects'),
    'pick_browse': (None, 'projects'),
    'pick_here': (None, 'projects'),
    'journey_guide': (None, None),
    'journey_do': (None, None),
    'journey_did': (None, None),
    'journey_skip': (None, None),
    'journey_stop': (None, None),
    'journey_next': ('overview', None),
    'journey_starters': (None, 'projects'),
    'scope_switch': (None, None),
    'capsules': ('overview', None),
    'customize_view': (None, None),
    'expand_box': (None, None),   # a compact box opened for review, on whichever page holds it (FR-CMP1)
    'mycelium_map': ('map', None),
    'bring_in': ('overview', None),
    'tab_focus': ('overview', None),
    'customize_tabs': ('overview', None),
    'square_scope': (None, 'square'),
    'assistant_scope': (None, None),
})

# Agent observability, people and access, Gnomon's audits and evals, self-healing (FR-OBS1, FR-PPL1, FR-EVL1,
# FR-HEAL1): where each control is.
CONTROL_PAGES.update({
    'agent_sessions_map': ('agent_sessions', None),
    'agent_sessions_snapshot': ('agent_sessions', None),
    'agent_observability_settings': (None, 'settings'),
    'agent_sessions_enable': ('overview', None),
    'agent_observability_hooks': ('overview', None),
    # each project's Gnomon posture (cockpit/static/gnomon_posture.js, FR-GNP1)
    'gnomon_posture_card': ('gnomon_posture', None), 'gnomon_posture_propose': ('gnomon_posture', None),
    'people_access': (None, 'settings'),
    'people_mode': (None, 'settings'),
    'people_name': (None, 'settings'),
    'people_add_user': (None, 'settings'),
    'people_invite': (None, 'settings'),
    'people_deactivate': (None, 'settings'),
    'people_map_group': (None, 'settings'),
    'people_role': (None, 'settings'),
    'people_views': (None, 'settings'),
    'people_idp': (None, 'settings'),
    'people_keys': (None, 'settings'),
    'people_test_token': (None, 'settings'),
    'people_delegate_agent': (None, 'settings'),
    'people_agents': (None, 'settings'),
    'viewing_as': (None, 'inbox_all'),
    'evals_run': ('checks', None),
    'evals_make_change': ('checks', None),
    'evals_history': ('checks', None),
    'evals_all': (None, 'health_all'),
    'evals_roles_run': (None, 'models'),
    'incidents_open': ('incidents', 'incidents_all'),
    'report_problem': (None, None),
    'give_feedback': (None, None),
    'investigate_incident': ('incidents', 'incidents_all'),
    'take_remedy': ('incidents', 'incidents_all'),
    'resolve_incident': ('incidents', 'incidents_all'),
    'approve_remedy': (None, 'incidents_all'),
    'retire_remedy': (None, 'incidents_all'),
    'prepare_fix': ('incidents', 'incidents_all'),
    'open_pr': ('incidents', 'incidents_all'),
    'approve_feedback': (None, 'incidents_all'),
    'about_help': (None, 'settings'),   # About and help (FR-PUB2)
})
# Never lost, who acted and decision triage (cockpit/static/neverlost.js, triage.js, whoacted.js; FR-NVL1).
CONTROL_PAGES.update({
    "why_ask": (None, None), "triage_assume": ("triage", None), "triage_open": ("triage", None),
    "assumption_grew": ("triage", None), "who_acted": ("who", None), "harness_effects": ("who", "settings"),
    "enforcement_set": ("who", "settings"),
})
CONTROL_PAGES.update({"triage_assume": ("triage", "decide"), "triage_open": ("triage", "decide")})   # FR-NVL2
# Agent operations, the AI architect's view (FR-AOP1): across projects and in a project's Agents capsule.
CONTROL_PAGES.update({control: ("agentops", "agentops_all") for control in (
    "agent_ops_window", "agent_ops_drill", "agent_ops_audit", "agent_ops_change", "agent_ops_price", "agent_skills")})
# The development board, its briefing, and the trace with the session hooks (devboard.js, devtrace.js; FR-DEV1).
CONTROL_PAGES.update({"dev_nudge": ("board", None), "dev_switch_persona": ("board", None),   # the briefing
                      "epics": ("board", None), "epic_new": ("board", None), "epic_link": ("board", None)})  # FR-S2
CONTROL_PAGES.update({"dev_briefing": ("board", None), "dev_seen": ("board", None),
                      "dev_filters": ("trace", None), "dev_hooks": ("trace", None)})

# Enforcement levels per environment (cockpit/static/enforcement.js, FR-ENF1): a project's view and Settings.
CONTROL_PAGES.update({
    "enforcement_levels": ("enforcement", None), "enforcement_platform": (None, "settings"),
    "enforcement_preview": ("enforcement", "settings"), "enforcement_pipeline": ("enforcement", None),
    "enforcement_take_pipeline": ("enforcement", None), "enforcement_repo": ("enforcement", None),
    "enforcement_ask": ("enforcement", None)})
# FR-ENF2: a review decided in place, stage names and the gate's stage; the Inbox's "View as everything".
CONTROL_PAGES.update({
    "enforcement_decide": ("enforcement", None), "enforcement_places": ("enforcement", None),
    "inbox_view_all": ("inbox", "inbox_all")})
# Rihmasto's structure per project and where the work went (structure.js, workbalance.js; FR-STR1).
CONTROL_PAGES.update({"structure_policy": ("align", "settings"), "structure_preview": ("align", "settings"),
                      "work_balance": ("overview", "insights_all")})
# People in the loop (cockpit/static/hitl.js, FR-HITL1): the project's view in the Govern capsule.
CONTROL_PAGES.update({c: ("loop", None) for c in (
    "hitl_waiting", "hitl_ask", "hitl_answer", "hitl_send", "hitl_link", "hitl_link_copy", "hitl_link_revoke",
    "hitl_nudge", "hitl_enforce", "hitl_channels", "act_many", "act_auto")})
# Observer links (cockpit/static/share.js, FR-SHR1): the Share page, outside every project.
CONTROL_PAGES.update({c: (None, "share") for c in (
    "observe_link", "observe_link_copy", "observe_revoke", "observe_watching", "observe_comments",
    "observe_suggestion", "observe_presence")})
# A project's own sources (cockpit/static/sources.js, FR-SRC1): in Project settings and What Rihmasto understood.
CONTROL_PAGES.update({c: ("overview", None) for c in (
    "sources_panel", "sources_map", "sources_change", "sources_stop", "sources_read", "sources_use_anyway",
    "sources_import", "sources_run", "sources_resume", "sources_review")})
CONTROL_PAGES.update({"evals_own_findings": ("checks", None)})     # its own findings in Health (FR-SRC2)
# A precise assessment (cockpit/static/assessment_precise.js, FR-ASP1): all on the project's Assessment view.
CONTROL_PAGES.update({c: ("assessment", None) for c in (
    "assessment_not_relevant", "assessment_secret_mark", "assessment_runner_map")})
# A clear landing and live tasks (cockpit/static/starthere.js, tasklive.js, runlog.js; FR-LND1).
CONTROL_PAGES.update({
    "wip_card": ("overview", None),   # work in progress (FR-WIP1)
    "start_here": ("overview", None), "start_here_hide": ("overview", None), "task_open": ("tasks", None),
    "task_filters": ("tasks", None), "task_start": ("tasks", None), "task_done": ("tasks", None),
    "task_handoff": ("tasks", None), "task_ask": ("tasks", None), "run_log_open": ("tasks", "jobs"),
    "run_log_copy": (None, "jobs")})
# Teams, the words a team or a project gives Rihmasto's terms, and what applies where (cockpit/static/teams.js,
# vocab.js, applieswhere.js; FR-TM1, FR-TM2, FR-TM3): Settings, a project's settings and a project's Vocabulary.
CONTROL_PAGES.update({
    "teams_page": (None, "settings"), "teams_set": (None, "settings"), "teams_preview": ("overview", "settings"),
    "teams_undo": (None, "settings"), "teams_move": ("overview", "settings"), "vocab_team": (None, "settings"),
    "vocab_project": ("vocabulary", None), "vocab_preview": ("vocabulary", "settings"),
    "vocab_undo": ("vocabulary", "settings"), "scope_view": (None, "settings")})
# Machines, asks between agents and machines, Test connection (cockpit/static/asks.js; FR-XAG1, FR-RCH1): Settings'
# Machines, a project's Agent channel, Home's waiting card, and Test connection wherever something is not reachable.
CONTROL_PAGES.update({
    "machines_page": (None, "settings"), "machine_add": (None, "settings"), "machine_remove": (None, "settings"),
    "reach_test": ("overview", "settings"), "asks_list": ("agents", None), "ask_put": ("agents", "settings"),
    "ask_copy": ("agents", None), "ask_answer": ("agents", None), "ask_withdraw": ("agents", None),
    "ask_link": ("agents", None), "asks_waiting": (None, "home")})

# Per-area registration blocks (F0): each area appends its own entries between its two markers below and
# nowhere else in this file, so areas built side by side merge without conflicts.
# An area's CONTROL_PAGES.update({...}) goes in its block.
# >>> health: Health and incidents: checks, causes, the health map
CONTROL_PAGES.update({"health_secret_mark": ("checks", "health_all")})   # in the Explain drawer, both places (FR-HLT1)
# <<< health
# >>> automations: Automations: runs, coverage, suggestions
CONTROL_PAGES.update({"automations_mode": ("automations", None)})   # audit or apply, a project's tab (FR-AUM1)
# <<< automations
# >>> signals: the Delivery square's signals and their sources
CONTROL_PAGES.update({c: (None, "square") for c in (
    "square_coverage", "signal_collect", "signal_read", "signal_stop", "signal_theme_change", "signal_mark",
    "signal_trace")})   # the Square (cockpit/static/square.js, FR-SIG1)
CONTROL_PAGES["try_build"] = ("try", None)   # Try it per build (cockpit/static/try_build.js)
# <<< signals
# >>> swarm: the agent swarm: sessions, reach, nudges
CONTROL_PAGES.update({"swarm_nudge": ("swarm", None), "swarm_withdraw": ("swarm", None)})   # swarm.js (FR-SWM1)
# <<< swarm
# >>> insights: Insights per persona
CONTROL_PAGES.update({"insights_lens": (None, "insights_all"), "insights_cell": (None, "insights_all"),
                      "playtest_map": ("insights", "insights_all"), "playtest_record": (None, "insights_all"),
                      "set_up_for_me": (None, "insights_all")})
# <<< insights
# >>> data: Data and context
CONTROL_PAGES.update({"data_sources": ("context", "data_all"), "record_trail": ("context", "data_all"),
                      "data_store_open": (None, "data_all"), "data_sync": ("context", "data_all"),
                      "data_ledgers": (None, "data_all")})    # the ledgers card, every project's (FR-DAT1-AC-10)
# <<< data
# >>> graph: the Knowledge graph
CONTROL_PAGES.update({"graph_cluster": ("graph", "graph_all"), "graph_formalize": ("graph", None),
                      "graph_propose": ("graph", None), "graph_fix": ("graph", "graph_all")})   # FR-GRV2
# <<< graph
# >>> status: project status, board and set-up, the scorecard (F1)
CONTROL_PAGES.update({"project_scan": ("overview", "projects"), "board_group": ("board", None),
                      "handoff_link": ("board", None), "models_list": (None, "models"),
                      "models_preset_all": (None, "models")})   # FR-STA1
# <<< status
# >>> fixes: fixes and batch apply (F2)
CONTROL_PAGES.update({"fixes_apply": ("overview", "projects")})   # Rihma suggests (cockpit/static/fixes.js)
# <<< fixes
# >>> decide: what waits on a decision, and batches on Jobs
CONTROL_PAGES.update({"decide_apply": ("triage", "decide"), "decide_row": ("triage", "decide"),
                      "batch_cancel": (None, "jobs")})   # cockpit/static/decidequeue.js, batches.js (FR-DEC1)
# <<< decide
# >>> connect: connected vs needed, IT's one view (FR-CNX1)
CONTROL_PAGES.update({c: ("itdata", "connections") for c in (
    "connect_test", "connect_disconnect", "connect_machine", "connect_mode")})   # connect.js, itdata.js
# <<< connect
# >>> context: the coding agents' context: their rules, drift, who reads what
CONTROL_PAGES.update({"agent_rules_record": ("aitools", "agentops_all"), "who_did": ("who", None)})   # FR-AGR1
# <<< context
# >>> govern: governance and delivery (FR-GOV1)
CONTROL_PAGES.update({"govern_mode": ("enforcement", "govern_all"), "ledger_anchor": ("ledger", None),
                      "ledger_activity": ("ledger", None)})   # govern.js
# <<< govern
# >>> automations-fixes: dismiss everywhere, related projects (FR-FIX1, FR-AUM1)
CONTROL_PAGES.update({"fixes_dismiss": ("overview", "projects"), "project_groups": ("automations", "automations_all"),
                      "project_group_join": ("automations", "automations_all"),
                      "project_group_dismiss": ("automations", "automations_all")})   # fixes.js
# <<< automations-fixes
# >>> insights-heal: since last time, now vs should by perspective, incidents by cause (FR-INS2-AC-2/7, FR-HEAL1-AC-14)
CONTROL_PAGES.update({"insights_since": ("insights", "insights_all"),
                      "insights_perspective": ("insights", "insights_all"),
                      "resolve_cause_incidents": ("incidents", "incidents_all")})   # insights_lens.js, heal_causes.js
# <<< insights-heal
# >>> context-knowledge: what each agent knows, how fresh, how deep, across projects (FR-CTX2)
CONTROL_PAGES.update({"context_reach": ("context", None), "context_lanes": ("context", None),
                      "context_depth": ("context", None), "data_coverage": (None, "data_all")})   # context_reach.js
# <<< context-knowledge
# >>> roles: one linked work hierarchy, role views, commits outside a session (FR-S2-AC-4..6, FR-ROL1, FR-DEV1-AC-8)
CONTROL_PAGES.update({"epic_accept": ("board", None), "epic_reopen": ("board", None), "epic_own_link": ("board", None),
                      "dev_commits_outside": ("board", None), "matrix_view": ("priorities", None),
                      "matrix_item": ("priorities", None), "product_view": ("product", None),
                      "link_suggest_accept": ("product", None)})   # epics_own.js, devboard.js, matrix.js, product
# <<< roles
# >>> teams-remote-access: a team's own settings (FR-TM8), the address others use (FR-RMT1)
CONTROL_PAGES.update({c: (None, "settings") for c in (
    "team_settings", "team_settings_set", "team_settings_undo",                 # cockpit/static/team_settings.js
    "reach_address", "reach_address_set", "reach_address_test")})             # cockpit/static/remote_access.js
# <<< teams-remote-access
# >>> drawn: the controls the cockpit draws that only read, or stay beside the folder or the command (FR-SET1-AC-10)
CONTROL_PAGES.update({
    "align_nothing": ("align", None), "assistant_cancel": (None, None),
    "allow_folder_add": (None, "settings"), "allow_folder_remove": (None, "settings"),
    "allow_root_yes": (None, "projects"), "scan_again": (None, "projects"), "scan_as_material": (None, "projects"),
    "open_adopted": (None, "projects"), "np_start": (None, "projects"), "propose_profile": (None, "projects"),
    "nav_projects": (None, "projects"), "open_unreadable": (None, "projects"),
    "baseline_how": ("overview", None), "baseline_stated_yes": ("overview", None),
    # the folder picker opens from Feed in a project (and from Settings' folders and a part's folder)
    **{c: (None, "projects") for c in ("pick_allow", "pick_choose", "pick_hidden", "pick_list", "pick_up")},
})
# <<< drawn
# >>> platform-models-folders-integrations: Gnomon's latest, a change's reach (FR-TM3), a failing model fixed
# (FR-MDL1), folders no project claims (FR-PRT1), what the code connects to that is not declared (FR-ITD1)
CONTROL_PAGES.update({"gnomon_latest_check": (None, "settings"), "scope_reach": (None, "settings"),
                      "models_fix": (None, "models"), "unclaimed_folder": (None, "projects"),
                      "unclaimed_dismiss": (None, "projects"), "integrations_detected_declare": ("itdata", None),
                      "integrations_detected_dismiss": ("itdata", None)})
# <<< platform-models-folders-integrations
# >>> live map: what needs you on the Live map (FR-LMP1)
CONTROL_PAGES["map_attention"] = ("map", None)   # the "things need you" list, cockpit/static/mycelium.js
# <<< live map
# >>> test runner: the one test-runner record (FR-TRN1)
CONTROL_PAGES.update({"test_runner_record": ("assessment", None)})   # testrunner.js, the tests card
# <<< test runner
# >>> board: the organic board's own work (FR-OBD1)
CONTROL_PAGES.update({c: ("board", None) for c in (
    "ob_card_open", "ob_proposal_apply", "board_move", "board_unmove", "board_hooks_start", "board_hooks_end",
    "board_prefs", "board_part", "scan_proposals", "scan_proposals_dismiss", "scan_proposals_restore",
    "scan_proposals_source", "scan_proposals_auto")})
CONTROL_PAGES.update({"scan_delivery_docs": ("overview", "projects")})   # deliverydocs.js on the status card
# <<< board
# >>> square-signals-feedback: acting on the Square's signals and themes (FR-SGA1, FR-FBX1)
CONTROL_PAGES.update({c: (None, "square") for c in (
    "square_volume", "signal_told", "signal_reopen", "signal_unmark", "signal_theme_rename", "signal_theme_merge",
    "signal_theme_noise", "signal_theme_unnoise", "signal_themes_all")})   # the Square (square_signals.js, signal_acts.js, square_theme_edit.js)
CONTROL_PAGES.update({"try_confirm": ("try", None), "try_reopen": ("try", None)})   # Try it (try_verdict.js)
CONTROL_PAGES["fbl_reopen"] = (None, "feedback")   # Not fixed on Your feedback (feedback_loop.js)
# <<< square-signals-feedback
# >>> graph-views: bubbles, layers, pinned nodes (FR-GRV3)
CONTROL_PAGES.update({"graph_expand": ("graph", "graph_all"), "graph_layers": ("graph", "graph_all"),
                      "graph_node_pin": ("graph", "graph_all")})   # graph_map.js, graph_panel.js, graph.js
# <<< graph-views
# >>> alerts-sources-portfolio: live sync alerts, what a scan read, the portfolio (w4)
CONTROL_PAGES.update({"sync_alerts": (None, None), "sync_alerts_filter": (None, None),   # the top bar's bell
                      "sync_alerts_investigate": (None, None), "health_scan_coverage": ("checks", "health_all"),
                      "portfolio_widget": (None, "home"), "portfolio_scan": (None, "home")})   # FR-SAL1, SCV1, PFL1
# <<< alerts-sources-portfolio
# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
CONTROL_PAGES.update({c: ("overview", None) for c in (
    "copy_card", "copy_read", "copy_set", "copy_check", "copy_history")})   # cockpit/static/machine_copy.js
CONTROL_PAGES.update({"adopt_machine": (None, "projects")})   # the New project dialog, Another machine
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
CONTROL_PAGES.update({c: ("devlive", "devlive_all") for c in (
    "devlive_window", "devlive_pull", "devlive_reading", "devlive_import", "devlive_forget", "devlive_folder")})
CONTROL_PAGES.update({c: (None, "devlive_all") for c in (
    "devlive_token_new", "devlive_token_revoke", "devlive_intake_help", "devlive_token_copy",
    "devlive_probe_download")})   # cockpit/static/devlive.js, devlive_setup.js
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
CONTROL_PAGES.update({c: ("destinations", None) for c in ("deploy_list", "deploy_follow", "deploy_unfollow",
                                                         "deploy_check", "deploy_changes", "deploy_suggest")})
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
CONTROL_PAGES.update({c: ("cloud", None) for c in (                 # cockpit/static/cloud_agents.js
    "cloud_outputs", "cloud_window", "cloud_output", "cloud_open_github", "cloud_why", "cloud_follow",
    "cloud_schedule", "cloud_reply", "cloud_waiting")})
CONTROL_PAGES.update({c: ("cloud", "agents_all") for c in (
    "cloud_identities", "cloud_identity_add", "cloud_identity_remove", "cloud_identity_ignore")})
CONTROL_PAGES["cloud_across"] = (None, "agents_all")                # Agent activity: waiting on you
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
CONTROL_PAGES.update({c: ("insights", "insights_all") for c in (   # cockpit/static/insights_in.js (FR-INS3)
    "insights_in", "insights_in_feed_add", "insights_in_feed_read", "insights_in_feed_stop", "insights_in_token",
    "insights_in_token_revoke", "insights_in_accept", "insights_in_dismiss", "insights_in_paste")})
CONTROL_PAGES["insights_in_route"] = (None, "insights_all")      # unrouted items wait on the page across projects
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
CONTROL_PAGES.update({c: ("agent_reviews", None) for c in (   # agentreviews.js (FR-ARV1, FR-ARV2)
    "agent_reviews_list", "agent_review_start", "agent_review_from_change", "agent_review_handoff",
    "agent_review_report", "agent_review_findings", "agent_review_accept", "agent_review_dismiss",
    "agent_review_withdraw")})
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
CONTROL_PAGES.update({"conn_test": ("overview", "settings"),          # beside every typed connection (conntest.js)
                      "conn_test_all": ("itdata", "connections")})   # a project's typed connections, Test all
# <<< conn

from kernel.control_pages_w5 import W5 as _W5  # noqa: E402

CONTROL_PAGES.update(_W5)
