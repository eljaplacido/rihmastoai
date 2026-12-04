"""UI and chat parity (FR-SET1): every way to change something is there by a click, in Ask Rihma and on the cockpit.

The owner (2026-11-24): "make sure that when you know how it happens I can also do it on a UIX level or by agent
request on chat." These tables say, for every control of the cockpit's map (cockpit/ui_map.json), how Ask Rihma
does the same; for every assistant action, the control that does it by hand; and for every signed command of the
command line, the cockpit route that does it, or why not. tests/test_parity.py reads them against the code, so a
control, an action or a command added without its other half fails until it gets one, or a recorded reason.

A control's chat path is one of:

- ``("action", name)``: an assistant action of kernel/assistant_rules.py ``ACTIONS``;
- ``("op", name)``: an ``act`` operation of kernel/assistant_ops.py ``OPS``;
- ``("walk", id)``: a walkthrough in Ask Rihma (kernel/walkthrough.py);
- ``("goal", intent)``: a goal plan's step (kernel/copilot.py ``INTENTS``);
- ``("chat", "module:function")``: Ask Rihma answers it with that function (kernel/setup_chat.py ...);
- ``("open", reason)``: Ask Rihma takes the person to it (Take me there), and the reason says why the act itself
  stays a click there: a file to download, a judgement made beside what it judges, a secret on IT's machine.

``READS`` are the controls that change nothing (a view, a filter, a copy, a preview).
"""

from __future__ import annotations

READS = frozenset({
    "persona", "lens", "palette", "assistant", "scan_source", "intake_summary", "track_pill", "download_output",
    "next_step", "shape_open", "models_open", "capability_faces", "access", "ai_tools", "ide_section",
    "runners_open", "runners_check", "project_runner", "automations_open", "walkthroughs", "align_suggestions",
    "insights_dimension", "insights_window", "insights_scope", "insights_export", "review_card", "paved_roads",
    "channel_panel", "agents_strip", "channel_trace", "goal_plan", "agent_activity",
    # the data and context layer (FR-CTX1), the Knowledge graph's view of it (FR-GRV1), Destinations (FR-DST1)
    "context_pack", "context_audit", "context_health", "graph_filters", "graph_mode", "graph_focus",
    "destinations_map", "destinations_where", "destinations_investigate",
    "itdata_map", "itdata_flow", "itdata_stores",      # IT's view of integrations and data (FR-ITD1)
    # real projects of every shape (FR-RPJ1): what the scan step and an adopted project's page show
    "scan_cancel", "kind_not_chosen", "adopted_state", "project_areas",
    "about_help",   # About and help (FR-PUB2): the version, the machine check and the guides, read only
    # FR-NVL1: asking why, a blocking decision opened, an assumption's trigger, who acted, what a harness enforces
    "why_ask", "triage_open", "assumption_grew", "who_acted", "harness_effects",
    "expand_box", "mycelium_map", "tab_focus", "bring_in"})   # FR-CMP1 + live map, lens focus, bring someone in

JUDGED = "a judgement made in place, beside what it judges, with its preview: Take me there opens it"
IT_ONLY = "IT's configuration, with a secret named on the server's machine: Take me there opens it"
LOCAL = "it runs in the person's own session on this machine: Take me there opens it"
CLEANUP = ("a clean-up is proposed and applied by IT or operations beside the stores it removes from, each item "
           "checked unchanged first: Take me there opens the Data and context page")
DELIVERY = ("a delivery or a publication is signed beside the environment's state and IT's deploy gate; Ask Rihma's "
            "\"where is this running?\" (kernel/destinations_cli.py chat_answer) takes the person there")
FOLDERS = ("a folder the cockpit may read is allowed by IT, or by a single operator after saying yes, beside the "
           "folder refused: Take me there opens it")
OWN_CODE = ("it runs the project's own code on this machine after the person's yes, beside the stated command: Take "
            "me there opens it")
PRESETS = ("a saved view names the filters set beside it; Ask Rihma opens the graph with filters read from the words "
           "(kernel/graph_assist.py open_answer), and Take me there saves them")

CHAT: dict[str, tuple[str, str]] = {
    "pause": ("action", "pause"), "resume": ("action", "resume"), "answer": ("action", "answer_question"),
    "assume": ("action", "let_rihma_assume"), "decide": ("action", "decide"), "report": ("action", "report_change"),
    "comment": ("action", "comment"), "customize": ("action", "layout_edit"), "theme": ("action", "theme"),
    "density": ("action", "theme"), "create_embed": ("action", "create_embed"),
    "validate_concept": ("action", "decide"), "runners_decide": ("action", "decide"),
    "insights_pin": ("action", "layout_edit"),
    "adopt_project": ("walk", "plug_in"), "confidential": ("walk", "plug_in"), "new_project": ("walk", "new_idea"),
    "add_material": ("walk", "documents"), "models_set": ("walk", "model"), "models_test": ("walk", "model"),
    "models_remove": ("walk", "model"), "models_private": ("walk", "model"), "models_preset": ("walk", "model"),
    "models_use_claude": ("walk", "model"), "models_use_codex": ("walk", "model"),
    "models_use_opencode": ("walk", "model"), "walk_plug_in": ("walk", "plug_in"),
    "walk_new_idea": ("walk", "new_idea"), "walk_documents": ("walk", "documents"), "walk_model": ("walk", "model"),
    "walk_tour": ("walk", "tour"),
    "ide_setup": ("goal", "handoff"), "handoff": ("goal", "handoff"), "integrations": ("goal", "connect"),
    "automations_template": ("goal", "schedule"),
    "shape_start": ("chat", "kernel.shape:start"), "shape_say": ("chat", "kernel.shape:say"),
    "shape_attach": ("chat", "kernel.shape:attach"), "shape_draft": ("chat", "kernel.shape:edit_draft"),
    "shape_create": ("chat", "kernel.shape:create"), "channel_post": ("op", "ask_agent"),   # FR-CHN2
    "setup_checklist": ("chat", "kernel.setup_chat:setup_answer"),
    "automations_suggest": ("chat", "kernel.setup_chat:suggest_answer"),
    "archived_projects": ("chat", "kernel.setup_chat:duplicates_answer"),
    "log_signal": ("op", "log_signal"), "build_pack": ("op", "build_pack"), "build_output": ("op", "build_outputs"),
    "build_outputs": ("op", "build_outputs"), "autopilot_stop": ("op", "stop_autopilot"),
    "run_assessment": ("op", "run_assessment"), "automations_new": ("op", "add_automation"),
    "automations_save": ("op", "add_automation"), "automations_describe": ("op", "add_automation"),
    "automations_run": ("op", "run_automation"), "automations_dry_run": ("op", "dry_run_automation"),
    "automations_pause": ("op", "pause_automation"), "automations_resume": ("op", "resume_automation"),
    "automations_remove": ("op", "remove_automation"), "automations_tags": ("op", "set_tags"),
    "health_run": ("op", "run_check"), "health_enable": ("op", "enable_check"),
    "health_disable": ("op", "disable_check"), "health_enable_all": ("op", "enable_check"),
    "checks_pause": ("op", "pause_check"), "checks_resume": ("op", "resume_check"),   # its settings kept (FR-CHK1)
    "align_scan": ("op", "align_scan"), "mark_all_reviewed": ("op", "review_done"),
    "channel_pause": ("op", "pause_channel"), "setup_do": ("op", "setup_step"),
    "automations_suggest_accept": ("op", "accept_suggestion"),
    "automations_suggest_dismiss": ("op", "dismiss_suggestion"), "archive_project": ("op", "archive_project"),
    "restore_project": ("op", "restore_project"), "remove_project": ("op", "remove_project"),
    "export_evidence": ("open", "the evidence pack is a file to download: Take me there opens the Evidence view"),
    "autonomy": ("open", "the autonomy cap is a compliance judgement with a reason: " + JUDGED),
    "track_settings": ("open", JUDGED), "checkpoint_look": ("open", JUDGED), "autopilot_start": ("open", JUDGED),
    "revoke_delegation": ("open", JUDGED), "choose_outputs": ("open", JUDGED), "modules": ("open", JUDGED),
    "revoke_embed": ("open", JUDGED), "project_settings": ("op", "set_kind"), "rewind_project": ("open", JUDGED),
    "go_ahead": ("open", JUDGED), "build_without_waiting": ("open", JUDGED), "posture": ("open", JUDGED),
    "assessment_changes": ("open", JUDGED), "runners_set": ("open", JUDGED), "automations_edit": ("open", JUDGED),
    "align_decide": ("open", JUDGED), "align_bulk": ("open", JUDGED), "review_mark": ("open", JUDGED),
    "align_triage": ("op", "align_triage"),     # the alignment's triage, Defer and Bring back (FR-ORG1)
    "review_digest": ("open", JUDGED), "choose_road": ("open", JUDGED), "channel_settle": ("open", JUDGED),
    "configure_gcp_road": ("open", IT_ONLY), "drive_connector": ("open", IT_ONLY),
    "console_run": ("open", LOCAL), "console_gnomon": ("open", LOCAL), "console_stop": ("open", LOCAL),
    "console_terminal": ("open", LOCAL), "console_settings": ("open", LOCAL),
    # FR-CTX1, FR-GRV1, FR-DST1
    "data_cleanup": ("open", CLEANUP), "data_apply": ("open", CLEANUP), "graph_presets": ("open", PRESETS),
    "data_demo_retire": ("op", "retire_demo_marker"),   # Ask Rihma proposes it when the marker is a leftover
    "graph_pin": ("action", "layout_edit"), "destinations_check": ("op", "check_destinations"),
    "destinations_deliver": ("open", DELIVERY), "destinations_promote": ("open", DELIVERY),
    "destinations_publish": ("open", DELIVERY),
    # FR-ITD1: IT's view of integrations and data; each write is an operation Ask Rihma proposes
    "itdata_check": ("op", "check_integrations"), "itdata_disable": ("op", "disable_connection"),
    "itdata_rotate": ("op", "remind_rotation"),
    # FR-RPJ1: the scan step's choices are the plug-in walkthrough's; an adopted project's watch is an operation
    "adopt_again": ("walk", "plug_in"), "adopt_take": ("walk", "plug_in"), "adopt_workspace": ("walk", "plug_in"),
    "adopt_usage": ("walk", "plug_in"), "scan_track": ("walk", "plug_in"), "use_local_model": ("walk", "model"),
    "allow_root": ("open", FOLDERS), "allow_folder": ("open", FOLDERS), "baseline_stated": ("open", OWN_CODE),
    "watch_setup": ("op", "set_watch"),
    # FR-NVL1: the triage answer in Ask Rihma carries the same confirm; an opt-out is a judgement with its reason
    "triage_assume": ("chat", "kernel.neverlost_chat:triage_answer"),
    "enforcement_set": ("open", "an opt-out of Gnomon's enforcement is a judgement with its reason, made beside what "
                                "each harness then enforces: Take me there opens Harness and enforcement"),
}

# Every assistant action, and the control that does it by hand (``act``: each operation's own, in its table).
ACTION_CONTROLS = {"open": "palette", "answer_question": "answer", "let_rihma_assume": "assume", "decide": "decide",
                   "pause": "pause", "resume": "resume", "report_change": "report", "comment": "comment",
                   "layout_edit": "customize", "theme": "theme", "create_embed": "create_embed", "act": "setup_do"}

IT_CLI = "IT's configuration, with secrets named in the server's environment: kept on IT's command line"
FILES = "it writes files into a folder on the operator's machine; the cockpit offers the same as downloads"
TERMINAL = "it works in a terminal on the operator's machine (docs/brownfield.md)"

# Every signed command of the command line: its cockpit route, or ("", why not).
CLI_ROUTES: dict[str, str] = {
    "adopt": "post_adopt", "align": "post_repo_alignment_decide", "answer": "post_answer", "assess": "post_assessment",
    "align-triage": "post_repo_alignment_triage",     # an alignment's triage (FR-ORG1)
    "assessment change": "post_assessment_changes", "assume": "post_assume",
    "automations accept": "post_suggestion_accept", "automations add": "post_automation",
    "automations describe": "post_automation_compose", "automations dismiss": "post_suggestion_dismiss",
    "automations edit": "put_automation", "automations pause": "post_automation_pause",
    "automations remove": "post_automation_remove", "automations resume": "post_automation_resume",
    "automations run-now": "post_automation_run", "automations tag": "put_project_tags", "autonomy set": "put_autonomy",
    "autopilot start": "post_autopilot_start", "autopilot stop": "post_autopilot_stop", "change": "post_change",
    "channel post": "post_channel", "checks disable": "post_check_disable", "checks enable": "post_check_enable",
    "checks run": "post_check_run", "concept edit": "post_concept_edit", "console": "post_console_run",
    "decide": "post_decide", "delegation grant": "post_autopilot_start", "delegation revoke": "post_delegation_revoke",
    "embed create": "post_embed", "embed revoke": "post_embed_revoke", "evidence": "post_evidence_export",
    "material add": "post_material", "models remove": "post_model_remove", "models set": "put_model",
    "models use": "post_models_use", "modules set": "put_modules", "new": "post_project", "output": "put_outputs",
    "pack": "post_pack_build", "posture confirm": "put_posture", "posture set": "put_posture",
    "project archive": "post_project_archive", "project remove": "post_project_remove",
    "project restore": "post_project_restore", "repo gate": "post_check_run", "review": "post_review_mark",
    "rewind": "post_rewind", "road choose": "put_project_road", "road configure": "put_road",
    "runners set": "put_runner", "settings": "put_settings", "setup": "post_project_setup", "shape": "post_shape",
    "shape attach": "post_shape_attach", "shape create": "post_shape_create", "shape edit": "put_shape_draft",
    "shape say": "post_shape_say", "shape start": "post_shape", "shell": "post_console_terminal",
    "signal log": "post_signal", "tracking look": "post_checkpoint_look", "tracking set": "put_tracking",
    "walkthrough": "post_walkthrough", "workspace open": "post_handoff", "intake": "post_project",
    "baseline": "post_baseline_stated", "data cleanup": "post_data_cleanup", "data apply": "post_data_apply",
    "demo": "post_demo_retire",     # `demo retire` signs; building a demo signs nothing (FR-AOP3)
    "destinations": "post_destinations_check", "publish": "post_publish",
}
CLI_WHY_NOT: dict[str, str] = {
    "autopilot relay": IT_CLI, "connector disable": IT_CLI, "connector enable": IT_CLI, "hooks add": IT_CLI,
    "hooks bind": IT_CLI, "hooks remove": IT_CLI, "relay cockpit": IT_CLI,
    "relay unsubscribe": IT_CLI, "tracking digest": IT_CLI, "contract export": FILES, "repo releases": FILES,
    "repo attach": TERMINAL, "repo contract": TERMINAL, "repo holdouts": TERMINAL, "repo scan": TERMINAL,
    "workspace submit": TERMINAL,
    "road rollback": "a rollback is operations' act from their terminal, after the incident card (kernel/operate.py)",
    "security accept": "a risk is accepted with an expiry by IT from the scan's own report; the cockpit shows it",
    "security ingest": "a SARIF file is ingested from the scanner's output on the operator's machine",
    "inputs refine": "the intake summary is read in the cockpit; asking a model to refine it is a terminal step",
    "integration declare": "a data integration is declared as a change in the Plan's Data integrations (a change "
                           "request, post_change); the command records it directly for IT",
    "integration withdraw": "withdrawn as a change in the Plan's Data integrations (post_change), as declared",
}

# The stable line's controls (assessment priorities and progress, jobs, the Inbox's batches, understanding, the folder
# picker, guided journeys, capsules and scope): reads, or the chat path that does the same.
READS = READS | frozenset({
    "assessment_progress", "assessment_progress_card", "scan_progress", "journey_next", "journey_starters",
    "journey_guide", "scope_switch", "capsules", "square_scope", "assistant_scope", "job_ask", "assessment_ask",
    "pick_browse", "pick_here"})
GUIDE = "the guide's own record, kept in the guided panel of Ask Rihma itself"
CHAT.update({
    "cancel_assessment": ("open", "a running assessment is cancelled beside its live progress: Take me there opens it"),
    "inbox_batch_decide": ("action", "decide"), "inbox_batch_assume": ("action", "let_rihma_assume"),
    "understood_correct": ("walk", "documents"), "customize_view": ("action", "layout_edit"),
    "customize_tabs": ("action", "layout_edit"),
    "journey_do": ("open", "a step is done through its own route, which has its own chat path: Take me there opens it"),
    "journey_did": ("open", GUIDE), "journey_skip": ("open", GUIDE), "journey_stop": ("open", GUIDE)})

# Agent observability, people and access, Gnomon's audits and evals, and self-healing (FR-OBS1, FR-PPL1, FR-EVL1,
# FR-HEAL1), merged into the stable line: reads, the chat path that does the same, or why it stays in place.
READS = READS | frozenset({
    "agent_observability_hooks", "evals_all", "evals_history", "incidents_open", "people_access", "people_agents",
    "people_test_token", "viewing_as"})
ACCESS = "who may do what is IT's configuration of people, groups and the provider, beside it: Take me there opens it"
HEALING = ("a person's judgement on what Rihma proposed, made beside the incident and its evidence: "
           "Take me there opens it")
CHAT.update({
    "agent_observability_settings": ("open", IT_ONLY), "agent_sessions_enable": ("open", JUDGED),
    "agent_sessions_map": ("open", JUDGED), "agent_sessions_snapshot": ("open", JUDGED),
    "evals_run": ("action", "run_eval"), "evals_make_change": ("open", JUDGED), "evals_roles_run": ("open", JUDGED),
    "give_feedback": ("action", "give_feedback"), "report_problem": ("action", "report_incident"),
    "investigate_incident": ("action", "investigate_incident"), "take_remedy": ("action", "take_remedy"),
    "approve_feedback": ("open", HEALING), "approve_remedy": ("open", HEALING), "retire_remedy": ("open", HEALING),
    "resolve_incident": ("open", HEALING), "prepare_fix": ("open", HEALING), "open_pr": ("open", HEALING),
    **{c: ("open", ACCESS) for c in ("people_add_user", "people_deactivate", "people_delegate_agent", "people_idp",
                                     "people_invite", "people_keys", "people_map_group", "people_mode", "people_name",
                                     "people_role", "people_views")}})
ACTION_CONTROLS.update({"run_eval": "evals_run", "report_incident": "report_problem",
                        "investigate_incident": "investigate_incident", "take_remedy": "take_remedy",
                        "give_feedback": "give_feedback"})
CLI_ROUTES.update({
    "agentobs map": "post_agent_sessions_map", "agentobs snapshot": "post_agent_sessions_snapshot",
    "agentobs settings": "put_agent_observability", "evals run": "post_eval_run",
    "evals change": "post_eval_finding_change", "evals roles": "post_role_evals_run",
    "access agent": "post_agent_persona", "access group": "post_people_group", "access idp": "put_people_idp",
    "access keys-fetch": "post_people_keys", "access link": "post_people_link", "access role": "post_people_role",
    "access solo": "post_people_solo", "access team": "post_people_mode", "access user-add": "post_people_user",
    "access user-set": "put_people_user"})
# Agent operations (FR-AOP1): the period and the drill-down read; the audit and a change are Ask Rihma operations.
READS = READS | frozenset({"agent_ops_window", "agent_ops_drill", "agent_skills"})   # skills: platform and project
CHAT.update({"agent_ops_audit": ("op", "record_agent_ops_audit"),
             "agent_ops_change": ("op", "file_agent_optimisation")})
CHAT["agent_ops_price"] = ("op", "set_model_price")      # pricing a model (FR-AOP2)
# The development board, its briefing and the trace (FR-DEV1): reads; "Got it" records the person's look beside the
# briefing it marks as read, and Ask Rihma's "what's next in development?" answers the same briefing (kernel/devask.py).
READS = READS | frozenset({"dev_briefing", "dev_filters", "dev_hooks"})
CHAT.update({"dev_seen": ("open", "a look is recorded beside the briefing it marks as read; Ask Rihma's \"what's "
                                  "next in development?\" gives the same briefing by rule: Take me there opens it")})
CLI_ROUTES.update({"dev seen": "post_dev_seen"})
# The briefing's nudge copies a message and its persona switch is a lens (FR-DEV1); epics (FR-S2): Ask Rihma shows the
# same tree and proposes the same signed create and link by rule (kernel/epic_chat.py), the person confirms them.
READS = READS | frozenset({"dev_nudge", "dev_switch_persona", "epics"})
CHAT.update({"epic_new": ("op", "create_epic"), "epic_link": ("op", "link_epic")})
CLI_ROUTES.update({"epics add": "post_epic", "epics link": "post_epic_link"})
CLI_WHY_NOT.update({"dev session": "a coding agent's session hook runs it in the person's own repository at each "
                                   "session start and end; the Trace view gives the hooks and what they recorded"})
# Enforcement levels per environment (FR-ENF1): Ask Rihma answers and proposes the same change by rule
# (kernel/enforcement_chat.py) and the person confirms it, signed; reading the pipeline and a preview change nothing.
READS = READS | frozenset({"enforcement_preview", "enforcement_pipeline", "enforcement_take_pipeline",
                           "enforcement_ask"})
CHAT.update({
    "enforcement_levels": ("chat", "kernel.enforcement_chat:answer"),
    "enforcement_platform": ("chat", "kernel.enforcement_chat:answer"),
    "enforcement_repo": ("open", "the repository to read is named beside what Rihmasto read of it: Take me there "
                                 "opens it")})
# FR-ENF2: a review decided on the Enforcement view is the Inbox's decide; stage names and the gate's stage are
# proposed by rule ("treat eu-west as production", "the gate's changes go to testing"); showing every role reads.
READS = READS | frozenset({"inbox_view_all"})
CHAT.update({
    "enforcement_decide": ("action", "decide"),
    "enforcement_places": ("chat", "kernel.enforcement_chat:answer")})
CLI_WHY_NOT.update({
    "access agent-decide": "an agent decides a card through the persona delegated to it, by its own signed request; "
                           "a person sees and revokes the delegation beside it"})

# Each project's Gnomon posture (FR-GNP1): the card is a read; Ask Rihma answers "how well is Gnomon governing this
# project?" and "what should I tighten first?" by rule (kernel/gnomon_posture/ask.py), and Take me there opens the
# view, where filing a suggestion as a change card is a judgement made beside the setting it names.
READS = READS | frozenset({"gnomon_posture_card"})
CHAT.update({"gnomon_posture_propose": ("open", JUDGED)})
CLI_ROUTES.update({"gnomon-posture propose": "post_gnomon_posture_propose"})

# People in the loop (FR-HITL1): what waits on whom and copying a new link change nothing; every other control is an
# Ask Rihma operation (kernel/hitl_chat.py OPS), but the channels, which are IT's with a key's name on its machine.
READS = READS | frozenset({"hitl_waiting", "hitl_link_copy"})
CHAT.update({"act_auto": ("op", "approval_rules"), "act_many": ("op", "actions_decide_batch")})   # FR-APL1
CHAT["ide_connect"] = ("op", "ide_connect")   # connect Claude Code or Cursor in the project's folder (FR-IDE2)
CHAT["parts_remove"] = ("op", "remove_part")   # a part taken out by its name in Ask (SW-ask-do-3)
CHAT["parts"] = ("op", "add_part")   # a repository or folder the project is made of (FR-PRT1)
CHAT["fb_loop"] = ("op", "report_feedback")   # the feedback loop you can see (FR-FBL1)
CHAT.update(dict.fromkeys(("fbl_take", "fbl_fixed", "fbl_confirm", "fbl_wont"),
                       ("op", "update_feedback")))   # a person moves an item on (FR-FBL1)
CHAT.update({
    "hitl_ask": ("op", "hitl_ask"), "hitl_answer": ("op", "hitl_answer"), "hitl_send": ("op", "hitl_send"),
    "hitl_link": ("op", "hitl_link"), "hitl_link_revoke": ("op", "hitl_revoke"), "hitl_nudge": ("op", "hitl_nudge"),
    "hitl_enforce": ("op", "hitl_enforce"), "hitl_channels": ("open", IT_ONLY)})
# What IT checks (FR-ITO1): the set, the defaults and the eval sets read; every change is an Ask Rihma operation
# (kernel/itops_chat.py OPS) the person confirms, signed.
READS = READS | frozenset({"itops_set", "itops_defaults", "itops_evalsets"})
CHAT.update({
    "itops_apply": ("op", "apply_it_checks"), "itops_run": ("op", "run_it_checks"),
    "itops_override": ("op", "change_it_check"), "itops_types": ("op", "set_it_types"),
    "itops_default_change": ("op", "change_it_default"), "itops_assess": ("op", "run_assessment_now"),
    "itops_evalset": ("op", "toggle_evalset")})
CLI_ROUTES.update({"itops apply": "post_itops_apply", "itops assess": "post_itops_assess"})

# Rihmasto's structure per project (FR-STR1): Ask Rihma proposes the same change by rule ("turn off the test-trace
# convention for this project") and the person confirms it, signed; the preview and where the work went change nothing.
READS = READS | frozenset({"structure_preview", "work_balance"})
CHAT.update({"structure_policy": ("chat", "kernel.structure_chat:answer")})

# Observer links (FR-SHR1): who watches, the guests' comments and copying a new link change nothing; making, revoking,
# confirming a suggestion and pausing following are Ask Rihma operations (kernel/observe_chat.py OPS).
READS = READS | frozenset({"observe_link_copy", "observe_watching", "observe_comments"})
CHAT.update({"observe_link": ("op", "observe_link"), "observe_revoke": ("op", "observe_revoke"),
             "observe_suggestion": ("op", "observe_suggestion"), "observe_presence": ("op", "observe_presence")})
CLI_ROUTES.update({"share link": "post_observe_link", "share revoke": "post_observe_revoke"})
# A project's own sources (FR-SRC1): the panel reads; mapping, stopping, reading again and an old plan used anyway are
# Ask Rihma operations (kernel/native_chat.py OPS); a field mapping, a results file and a run stay beside what they
# touch.
READS = READS | frozenset({"sources_panel"})
CHAT.update({
    "sources_map": ("op", "map_source"), "sources_stop": ("op", "stop_source"), "sources_read": ("op", "read_sources"),
    "sources_use_anyway": ("op", "use_old_plan"),
    "sources_change": ("open", "a field mapping is changed beside the files it reads and the records they give: Take "
                               "me there opens it; Ask Rihma maps a source by its words (\"use rules/*.json as "
                               "requirements\")"),
    "sources_import": ("open", "a results file is chosen on the person's own machine, with the time it was produced: "
                               "Take me there opens it"),
    "sources_run": ("open", OWN_CODE)})
CLI_ROUTES.update({
    "sources map": "post_native_map", "sources change": "post_native_map", "sources stop": "post_native_stop",
    "sources read": "post_native_read", "sources use-anyway": "post_native_use_anyway",
    "sources import": "post_native_import", "sources run": "post_native_run"})

# Said truly (FR-SRC2): Resume is the same map of a stopped source (Ask Rihma: "resume SRC-2"); the review step and
# the own findings in Health are reads (the review opens Alignment, whose Accept is its own).
READS = READS | frozenset({"sources_review", "evals_own_findings"})
CHAT["sources_resume"] = ("op", "map_source")

# A precise assessment (FR-ASP1): a verdict on a finding and the project's own runner are Ask Rihma operations it
# proposes by rule (kernel/assess_headline.py answer), confirmed and signed; the two lines on top are assessment_ask's.
CHAT.update({"assessment_not_relevant": ("op", "dismiss_finding"), "assessment_secret_mark": ("op", "mark_secret"),
             "assessment_runner_map": ("op", "map_runner")})
CLI_ROUTES.update({"assessment verdict": "post_assessment_verdict", "assessment runner": "post_assessment_runner"})

# A clear landing and live tasks (FR-LND1): Start here, opening a task, its filters, asking about it and a whole log
# change nothing; Ask Rihma answers "what should I do here?" with the same steps (kernel/start_here_chat.py), and a
# task's start, done and hand-off are Ask Rihma operations (kernel/start_here_chat.py OPS) and signed commands.
READS = READS | frozenset({"start_here", "task_open", "task_filters", "task_ask", "run_log_open", "run_log_copy"})
# Work in progress (FR-WIP1): reading the working copy changes nothing; Ask Rihma's "what am I in the middle of?"
# answers it by rule (kernel/wip_chat.py), `rihmasto wip` prints it.
READS = READS | frozenset({"wip_card"})
CHAT.update({
    "start_here_hide": ("open", "hiding Start here is a person's own choice of what they see, made on the panel; "
                                "Ask Rihma's \"what should I do here?\" gives the same steps by rule "
                                "(kernel/start_here_chat.py)"),
    "task_start": ("op", "start_task"), "task_done": ("op", "mark_task_done"), "task_handoff": ("op", "hand_off_task")})
CLI_ROUTES.update({"task start": "post_task_start", "task done": "post_task_done", "task handoff": "post_task_handoff"})

# Teams, their words and what applies where (FR-TM1, FR-TM2, FR-TM3): the page, the previews and the scope view only
# read; every change is answered and proposed by rule (kernel/teams_chat.py), the person confirms it, signed.
READS = READS | frozenset({"teams_page", "teams_preview", "vocab_preview", "scope_view"})
CHAT.update({c: ("chat", "kernel.teams_chat:answer") for c in (
    "teams_set", "teams_undo", "teams_move", "vocab_team", "vocab_project", "vocab_undo")})
CLI_ROUTES.update({"teams create": "post_team", "teams set": "put_team", "teams move": "post_project_team",
                   "teams undo": "post_team_undo", "vocab set": "put_project_vocabulary",
                   "vocab undo": "post_vocabulary_undo"})
# Machines, asks between agents and machines, Test connection (FR-XAG1, FR-RCH1): seeing them and testing a connection
# change nothing; a machine or an ask is proposed by rule (kernel/asks_chat.py) and the person confirms it, signed.
# Copying an ask and making its reply link stay clicks beside the ask: the clipboard is the person's, a link shown once.
READS = READS | frozenset({"machines_page", "reach_test", "asks_list", "asks_waiting"})
CHAT.update({c: ("chat", "kernel.asks_chat:answer") for c in (
    "machine_add", "machine_remove", "ask_put", "ask_answer", "ask_withdraw",
    "automations_runner_confirm")})   # "add the runner label build-box to laptop" (FR-AUM1)
CHAT.update({"ask_copy": ("open", "the message goes to the person's own clipboard, beside the ask: Take me there "
                                  "opens it"),
             "ask_link": ("open", "a reply link is shown once, beside the ask it answers: Take me there opens it")})
CLI_ROUTES.update({"machines add": "post_machine", "machines remove": "post_machine_remove", "asks put": "post_ask",
                   "asks copy": "post_ask_copy", "asks answer": "post_ask_answer", "asks withdraw": "post_ask_withdraw",
                   "asks link": "post_ask_link"})

# Per-area registration blocks (F0): each area appends its own entries between its two markers below and
# nowhere else in this file, so areas built side by side merge without conflicts.
# An area's READS, CHAT, CLI_ROUTES and CLI_WHY_NOT entries go in its block.
# >>> health: Health and incidents: checks, causes, the health map
# FR-HLT1: a person's mark on secret-scan hits, from Health's Explain drawer or "mark settings.py as a fixture
# because ..." (kernel/health_chat.py); a cause's fix is apply_fixes (fixes_apply), the drawer itself only reads.
CHAT["health_secret_mark"] = ("op", "mark_check_secret")
# <<< health
# >>> automations: Automations: runs, coverage, suggestions
# What runs where, the run timeline and a run's trace only read (FR-AUM1); a suggestion is set up through Rihma's
# fixes (apply_fixes), and a project's audit-or-apply mode is proposed by rule (kernel/automation_chat.py), signed.
CHAT["automations_mode"] = ("op", "set_automation_mode")
# <<< automations
# >>> signals: the Delivery square's signals and their sources
# FR-SIG1: where users talk, connected on a confirmation and collected every morning; a theme made a change; a signal
# marked (kernel/signals_chat.py). Coverage, a signal's drawer and Try it per build only read.
CHAT.update({"signal_collect": ("op", "connect_signal_source"), "signal_read": ("op", "read_signal_source"),
             "signal_stop": ("op", "stop_signal_source"), "signal_theme_change": ("op", "theme_to_change"),
             "signal_mark": ("op", "mark_signal")})
READS = READS | frozenset({"square_coverage", "signal_trace", "try_build"})
# <<< signals
# >>> swarm: the agent swarm: sessions, reach, nudges
# Nudge any coding agent and take a nudge back (FR-SWM1): proposed by rule (kernel/swarm_chat.py), signed on Confirm.
CHAT.update({"swarm_nudge": ("op", "nudge_agent"), "swarm_withdraw": ("op", "withdraw_nudge")})
# <<< swarm
# >>> insights: Insights per persona
# A lens, a now-vs-should cell and the play-test map only read (FR-INS2); a play-test is recorded, signed, and "Set it
# up for me" applies Rihma's fixes (apply_fixes) for the project in one signed batch.
READS = READS | frozenset({"insights_cell", "playtest_map"})
CHAT["insights_lens"] = ("chat", "kernel.insights_chat:lens_answer")
CHAT["playtest_record"] = ("op", "record_playtest")
CHAT["set_up_for_me"] = ("op", "apply_fixes")
# <<< insights
# >>> data: Data and context
# Sources and their freshness, a record's trail and a store's contents only read (FR-DAT1); a source is read again
# through Rihma's fixes (apply_fixes) or its own button, and an adopted project's code is synced, signed.
READS = READS | frozenset({"data_sources", "record_trail", "data_store_open", "data_ledgers"})
CHAT["data_sync"] = ("op", "sync_upstream")
CHAT["data_cleanup"] = ("chat", "kernel.data_chat:disk_answer")   # what takes the disk, what can go (FR-DAT1)
# <<< data
# >>> graph: the Knowledge graph
# Grouping the map changes nothing; a cluster is formalized by rule (kernel/graph_chat.py) as a named group or a
# change, which the person confirms, signed (FR-GRV2).
READS = READS | frozenset({"graph_cluster"})
CHAT.update({"graph_formalize": ("op", "name_group"), "graph_propose": ("op", "file_change"),
             "graph_fix": ("op", "read_areas")})
# <<< graph
# >>> status: project status, board and set-up, the scorecard (F1)
# Scan this project, the organic board, hand-off states and model presets (FR-STA1, kernel/status_chat.py)
CHAT.update({"project_scan": ("op", "scan_project"), "models_preset_all": ("op", "set_models_preset"),
             "handoff_link": ("op", "link_handoff")})
READS = READS | frozenset({"models_list", "board_group"})   # Find models, and the Board's Group by: read only
# <<< status
# >>> fixes: fixes and batch apply (F2)
CHAT["fixes_apply"] = ("op", "apply_fixes")   # what to fix first, applied to every project it fits (FR-FIX1)
# <<< fixes
# >>> decide: what waits on a decision, and batches on Jobs
# Rihma's proposed decisions settled in one signed batch, a running batch stopped (FR-DEC1, kernel/decide_chat.py);
# a row's drill drawer only reads.
CHAT.update({"decide_apply": ("op", "apply_decisions"), "batch_cancel": ("op", "cancel_batch")})
READS = READS | frozenset({"decide_row"})
# <<< decide
# >>> connect: connected vs needed, IT's one view (FR-CNX1)
# Test, Disconnect, Register the machine and audit only or apply: proposed by rule (kernel/connect_chat.py), signed.
CHAT.update({"connect_test": ("op", "test_connection"), "connect_disconnect": ("op", "disconnect_connection"),
             "connect_machine": ("op", "register_machine"), "connect_mode": ("op", "set_connect_mode")})
# Use my local model: Ask Rihma now proposes the change itself ("use my local model for the blocked roles"), signed.
CHAT["use_local_model"] = ("op", "use_local_model")
# <<< connect
# >>> context: the coding agents' context: their rules, drift, who reads what
# Rihmasto records the agents' rules from the code, signed (kernel/agent_rules_chat.py, FR-AGR1); the other fixes
# (an agent handed the change to its rule files) are apply_fixes. Who did what only reads.
CHAT["agent_rules_record"] = ("op", "record_agent_rules")
READS = READS | frozenset({"who_did"})
# <<< context
# >>> govern: governance and delivery: now vs should per area, the delivery trace, the ledger as evidence
# Audit or enforce an area, and anchor the ledger: proposed by rule (kernel/govern_chat.py), confirmed and signed
# (FR-GOV1); the panels, the trace and the ledger's records only read, and a fix is apply_fixes (fixes_apply).
CHAT.update({"govern_mode": ("op", "set_govern_mode"), "ledger_anchor": ("op", "anchor_ledger")})
READS = READS | frozenset({"ledger_activity"})   # the ledger's records per day and its kind-of-actor filter: a read
# Filing a Gnomon setting and a project's levels preset are now also done from the chat, as Rihma's governance fixes
# (kernel/govern_scorecard.py) or proposed by rule: the same signed routes as these two controls.
CHAT.update({"gnomon_posture_propose": ("op", "file_posture_suggestion"),
             "enforcement_levels": ("op", "set_enforcement_preset")})
# <<< govern
# >>> automations-fixes: dismiss everywhere, related projects, CI history and what runs next (FR-FIX1, FR-AUM1)
# A suggestion dismissed on every project it fits, signed once (kernel/fixes_dismiss.py); related projects joined
# under one shared watch or dismissed there (kernel/project_groups_chat.py); the groups themselves only read.
CHAT.update({"fixes_dismiss": ("op", "dismiss_fixes"), "project_group_join": ("op", "join_project_group"),
             "project_group_dismiss": ("op", "dismiss_project_group")})
READS = READS | frozenset({"project_groups"})
# <<< automations-fixes
# >>> insights-heal: Insights since last time and by perspective; incidents resolved by cause (wave 3)
# What changed since the last assessment and now vs should by perspective only read (FR-INS2-AC-7, FR-INS2-AC-2);
# a cause's incidents are resolved with one signature, proposed by rule (kernel/incident_causes_chat.py, HEAL1-AC-14).
READS = READS | frozenset({"insights_since", "insights_perspective"})
CHAT["resolve_cause_incidents"] = ("op", "resolve_cause_incidents")
# <<< insights-heal
# >>> context-knowledge: what each agent knows, how fresh, how deep, across projects (FR-CTX2)
# The reach matrix, the freshness lanes, the reading depth and the coverage grid only read (kernel/knowledge_chat.py
# answers each); a source behind is read again through Rihma's fixes (apply_fixes), the code synced (data_sync).
READS = READS | frozenset({"context_reach", "context_lanes", "context_depth", "data_coverage"})
# <<< context-knowledge
# >>> epics-roles-devbrief: one linked work hierarchy, role views, commits outside a session
# An epic accepted or reopened, and a project's own epic linked or brought in, by rule (kernel/epic_acts_chat.py) or
# by a click, signed (FR-S2-AC-4..6); a suggested link is the epic's own link_epic (FR-ROL1-AC-3). Priorities, Product,
# an item opened from them and the briefing's commits outside a session only read (FR-ROL1, FR-DEV1-AC-8).
CHAT.update({"epic_accept": ("op", "accept_epic"), "epic_reopen": ("op", "reopen_epic"),
             "epic_own_link": ("op", "link_own_epic"), "link_suggest_accept": ("op", "link_epic")})
READS = READS | frozenset({"matrix_view", "matrix_item", "product_view", "dev_commits_outside"})
# <<< epics-roles-devbrief
# >>> teams-remote-access: a team's own settings (FR-TM8), the address others use (FR-RMT1)
# Reading a team's settings, the walkthrough and the address Test change nothing; a team's settings, their undo and the
# address others use are proposed by rule (kernel/team_settings_chat.py, kernel/remote_access_chat.py), confirmed and
# signed.
READS = READS | frozenset({"team_settings", "reach_address", "reach_address_test"})
CHAT.update({"team_settings_set": ("chat", "kernel.team_settings_chat:answer"),
             "team_settings_undo": ("chat", "kernel.team_settings_chat:answer"),
             "reach_address_set": ("chat", "kernel.remote_access_chat:answer")})
# <<< teams-remote-access
__import__("kernel.parity_more").parity_more.extend(globals())   # drawn controls, closed opens, MCP (SET1-AC-10..12)
__import__("kernel.parity_late").parity_late.extend(globals())   # platform, live map, test runner (wave 3)
__import__("kernel.parity_acts").parity_acts.extend(globals())   # Board, signals, graph views, alerts (pass 4)
# The build areas' rows (C18), each area's in its own block of kernel/parity_areas.py.
_AREAS = __import__("kernel.parity_areas", fromlist=["CHAT"])
READS = READS | frozenset(_AREAS.READS)
CHAT.update(_AREAS.CHAT)
CLI_ROUTES.update(_AREAS.CLI_ROUTES)
CLI_WHY_NOT = {k: v for k, v in CLI_WHY_NOT.items() if k not in _AREAS.CLI_ROUTES}   # a route now (SIG1-AC-16)
CLI_WHY_NOT.update(_AREAS.CLI_WHY_NOT)
