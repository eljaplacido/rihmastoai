"""Solo mode in the cockpit: a write signed with the persona it needs, and the Inbox through every persona
(D-0024 item 4, FR-PPL1, kernel/solo.py).

A write whose body says ``"as_needed": true`` (the page sends it while a person views "everything") is
signed with the persona that write needs among those the person holds: in solo mode every persona, in team
mode those granted on the project. ``NEEDS`` says, for **every** write route, which personas may make it, from
the same lists the kernel checks (tests/test_wiring_r3.py keeps it whole): ``HELD`` for a write any persona
makes, which keeps the persona sent when the person holds it (a change or a signal keeps its source's persona).
The persona chosen is the one sent when it fits, else the first of the list the person holds. A body that
names its persona without ``as_needed`` is never changed, and IT's access file keeps explicit personas.

``inbox`` is the Inbox with ``?persona=*``: every open card the person may decide in any persona they hold,
each with ``decide_as``, the persona its decision will be signed with.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

from kernel import adopt_stated, feedback, heal_fix, immune, native_sources, role_evals
from kernel import agentobs as kobs
from kernel import gnomon_posture as kgp
from kernel import automations as kau
from kernel import autonomy as kautonomy
from kernel import console as kconsole
from kernel import embeds as kembeds
from kernel import harness_enforcement as kenf
from kernel import enforcement as kenforcement
from kernel import structure_policy as kstructure
from kernel import teams as kteams
from kernel import vocab_edit as kvocab_edit
from kernel import evidence_pack as kevidence
from kernel import gnomon_evals as ge
from kernel import gnomon_evals_run as gr
from kernel import modules as kmodules
from kernel import outputs as koutputs
from kernel import posture as kposture
from kernel import project_material as kadded
from kernel import rewind as krewind
from kernel import solo as ksolo
from kernel import task_detail as ktask
from kernel import track as ktrack
from kernel.agentops_optimise import AUDITORS as AGENT_AUDITORS
from kernel.canon import CARD_DECIDERS, Canon, deciders_of
from kernel.checks import ENABLERS as CHECK_ENABLERS
from kernel.checks.store import check_of
from kernel.data_stores import CLEANERS
from kernel.delegation import delegations
from kernel.demo_home import RETIRERS as DEMO_RETIRERS
from kernel.destinations_cli import DELIVERERS
from kernel.epics import DECIDERS as EPIC_WRITERS
from kernel.itdata_actions import CHECKERS as ITD_CHECKERS   # integrations and data (FR-ITD1)
from kernel.itdata_actions import DISABLERS as ITD_DISABLERS
from kernel.itdata_actions import REMINDERS as ITD_REMINDERS
from kernel.itops import DEFAULTERS as ITO_DEFAULTERS   # what IT checks (FR-ITO1)
from kernel.itops import SETTERS as ITO_SETTERS
from kernel.itops_assess import OTHERS as ITO_ASSESSORS
from kernel.itops_evals import ENABLERS as ITO_EVALSETS
from kernel.people import PERSONAS
from kernel.project_archive import ARCHIVERS
from kernel.publish import PUBLISHERS
from kernel.safestop import MAY_PAUSE
from kernel.team import ADMINS

Needs = Callable[[Any, dict[str, str], dict[str, Any]], tuple[str, ...]]


def _fixed(personas: tuple[str, ...]) -> Needs:
    return lambda factory, groups, body: tuple(personas)


def _held(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """Any persona may make this write: the one sent is kept when the person holds it."""
    return PERSONAS


HELD: Needs = _held
IT_ONLY = _fixed(("it",))
# Who reads a folder (kernel/source_guard.py READERS); IT first for allowing one, as IT's access file wants.
READERS = ("business_owner", "product_owner", "developer", "it")


def _card(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    try:
        return tuple(deciders_of(Canon(factory.project(groups["pid"])).get_card(groups["cid"])))
    except (KeyError, OSError, ValueError):
        return ()


def _question(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A question put to a person through a card: that card's deciders; else anyone answers or assumes."""
    try:
        canon = Canon(factory.project(groups["pid"]))
        q = canon.question(groups["qid"])
        return tuple(deciders_of(canon.get_card(q["card"]))) if q.get("card") else CARD_DECIDERS["question"]
    except (KeyError, OSError, ValueError):
        return CARD_DECIDERS["question"]


def _revoke(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A delegation is revoked by a persona that decides one of its kinds (kernel/delegation.py may_revoke)."""
    try:
        d = next(x for x in delegations(factory.project(groups["pid"])) if x["id"] == groups["did"])
    except (KeyError, OSError, ValueError, StopIteration):
        return PERSONAS
    return tuple(dict.fromkeys(p for k in d.get("kinds") or [] for p in CARD_DECIDERS.get(k, ())))


def _automation(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """The personas the automation's action allows (kernel/automations.py ACTIONS): the draft's, or the kept one's."""
    spec = body.get("automation") if isinstance(body.get("automation"), dict) else None
    try:
        spec = spec or kau.get(factory, groups["aid"])
        return tuple(kau.ACTIONS[spec["action"]["kind"]]["personas"])
    except (KeyError, OSError, TypeError, ValueError):
        return PERSONAS


def _console(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """The personas the project's console allows (kernel/console.py settings)."""
    try:
        return tuple(kconsole.settings(factory.project(groups["pid"]))["personas"])
    except (KeyError, OSError, ValueError):
        return kconsole.DEFAULT_PERSONAS


def _runs_code(factory: Any, groups: dict[str, str], runs_code: bool, enablers: tuple[str, ...]) -> tuple[str, ...]:
    return _console(factory, groups, {}) if runs_code else enablers


def _check(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A check that runs code is the console's personas'; the others, the checks' enablers (kernel/checks)."""
    try:
        check, _ = check_of(unquote(groups.get("key") or str(body.get("key") or "")))
    except ValueError:
        return CHECK_ENABLERS
    return _runs_code(factory, groups, check.runs_code, CHECK_ENABLERS)


def _eval(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A Gnomon audit that runs code is the console's personas'; the others, the evals' enablers."""
    try:
        ev = ge.find(groups["eid"])
    except (KeyError, ValueError):
        return gr.ENABLERS
    return _runs_code(factory, groups, ev.runs_code, gr.ENABLERS)


def _pull_request(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """Rihmasto's own repository: IT (or the solo person, kernel/heal_approval.py); a project's, its approvers."""
    try:
        target = heal_fix.get(factory, groups["fid"])["target"]
    except (KeyError, OSError, ValueError):
        return heal_fix.PROJECT_APPROVERS
    return heal_fix.RIHMASTO_APPROVERS if target == "rihmasto" else heal_fix.PROJECT_APPROVERS


NEEDS: dict[str, Needs] = {
    "post_decide": _card,
    "post_pause": _fixed(MAY_PAUSE), "post_resume": _fixed(MAY_PAUSE), "post_advance": _fixed(MAY_PAUSE),
    "post_autopilot_start": _fixed(MAY_PAUSE), "post_autopilot_stop": _fixed(MAY_PAUSE),
    "put_settings": _fixed(krewind.CHANGERS), "post_rewind": _fixed(krewind.CHANGERS),
    "post_settings_preview": _fixed(krewind.CHANGERS),
    "post_material": _fixed(kadded.ADDERS),
    "put_autonomy": _fixed(kautonomy.SETTERS), "put_project_autonomy": _fixed(kautonomy.SETTERS),
    "put_posture": _fixed(kposture.SETTERS), "post_posture_preview": _fixed(kposture.SETTERS),
    "post_evidence_export": _fixed(kevidence.EXPORTERS), "post_pack_build": _fixed(kevidence.EXPORTERS),
    "put_outputs": _fixed(koutputs.CHOOSERS), "post_outputs_build": _fixed(koutputs.BUILDERS),
    "post_embed": _fixed(kembeds.CREATORS), "post_embed_revoke": _fixed(kembeds.CREATORS),
    "post_comment_promote": _fixed(("product_owner", "business_owner")),
    "post_concept_edit": _fixed(CARD_DECIDERS["concept"]),
    "post_plan_requirement": _fixed(CARD_DECIDERS["approval"]),
    "put_tracking": _fixed(ktrack.SETTERS), "post_checkpoint_look": _fixed(ktrack.LOOKERS),
    "put_modules": _fixed(kmodules.SETTERS), "put_project_modules": _fixed(kmodules.SETTERS),
    "put_road": IT_ONLY, "put_project_road": IT_ONLY, "put_model": IT_ONLY, "post_model_remove": IT_ONLY,
    "post_models_use": IT_ONLY, "post_models_use_local": IT_ONLY, "post_model_test": IT_ONLY, "put_runner": IT_ONLY,
    # questions and assumptions, delegations (the earlier routes it missed)
    "post_answer": _question, "post_assume": _question, "post_settle": _fixed(CARD_DECIDERS["question"]),
    "post_delegation_revoke": _revoke,
    # automations (kernel/automations.py ACTIONS: each action names who may have it)
    **{name: _automation for name in ("post_automation", "put_automation", "post_automation_preview",
                                      "post_automation_pause", "post_automation_resume", "post_automation_remove",
                                      "post_automation_run", "post_automation_dry_run")},
    # folders, adoption and an adopted project's own commands
    "post_adopt": lambda f, g, body: (("developer", "it") if str(body.get("source") or "").strip().startswith(
        "machine:") else READERS),   # from another machine: a developer or IT (C14, kernel/machine_source.py)
    "post_source_preview": _fixed(READERS), "post_source_scan": _fixed(READERS),
    "post_source_scan_cancel": _fixed(READERS),
    "post_source_root": _fixed(("it", *READERS[:3])), "post_source_root_remove": _fixed(("it", *READERS[:3])),
    "post_baseline_stated": _fixed(adopt_stated.RUNNERS),
    # checks, the console and Gnomon's audits (code that runs is the console's personas')
    "post_check_enable": _check, "post_check_disable": _check, "post_check_run": _check, "post_checks_enable": _check,
    "post_check_pause": _check, "post_check_resume": _check,
    "post_console_run": _console, "post_console_stop": _console, "post_console_terminal": _console,
    "put_console_settings": _fixed(kconsole.SETTERS),
    "post_eval_run": _eval, "post_role_evals_run": _fixed(role_evals.ENABLERS),
    # agent observability (FR-OBS1)
    "put_agent_observability": _fixed(kobs.SETTERS), "post_agent_sessions_map": _fixed(kobs.MAPPERS),
    "post_agent_sessions_snapshot": _fixed(kobs.MAPPERS),
    # each project's Gnomon posture (kernel/gnomon_posture, FR-GNP1): a developer or IT files a suggestion
    "post_gnomon_posture_propose": _fixed(kgp.FILERS),
    # self-healing (FR-HEAL1): approvals by those who may approve, or the solo person
    "post_fix_pr": _pull_request, "post_remedy_approve": _fixed(immune.APPROVERS),
    "post_remedy_retire": _fixed(immune.APPROVERS), "post_feedback_settle": _fixed(feedback.APPROVERS),
}
# Settings > People and access (cockpit/people_routes.py): only IT changes who works here.
NEEDS.update({name: _fixed(ADMINS) for name in (
    "post_people_mode", "post_people_user", "put_people_user", "post_people_link", "post_people_group",
    "post_people_role", "put_people_views", "put_people_idp", "post_people_keys", "post_people_test_token")})
# Writes any persona makes: the persona sent is kept (a change, a signal or a comment keeps its source's).
NEEDS.update({name: HELD for name in (
    "post_project", "post_profile_propose", "post_shape", "post_shape_say", "post_shape_attach", "post_shape_create",
    "put_shape_draft", "post_signal", "post_signal_triage", "post_change", "post_comment", "post_assistant",
    "put_layout", "post_link", "post_watch", "post_areas", "post_assessment", "post_assessment_changes",
    "post_repo_alignment_scan", "post_repo_alignment_decide", "put_project_tags", "post_review_done",
    "post_review_mark", "put_review_digest", "post_walkthrough", "post_walkthrough_reply", "post_walkthrough_confirm",
    "post_walkthrough_cancel", "post_channel", "post_channel_pause", "post_channel_resume", "post_channel_settle",
    "post_handoff", "post_agent_persona", "post_people_solo", "post_eval_finding_change", "post_incident",
    "post_incident_investigate", "post_incident_remedy", "post_incident_resolve", "post_incident_fix",
    "post_feedback", "post_investigate_sync", "post_research", "post_research_propose", "post_telegram_send",
    "post_card_endorse", "post_action_request", "post_action_decide", "post_actions_decide_batch",
    "post_feedback_loop", "post_feedback_loop_item")})   # the feedback loop you can see (FR-FBL1)
NEEDS["put_telegram"] = _fixed(("it",))
NEEDS["put_quorum"] = _fixed(("it", "business_owner", "compliance", "product_owner"))
NEEDS["put_path_guard"] = _fixed(("developer", "it", "product_owner"))
NEEDS["put_approval_rules"] = _fixed(("developer", "it", "product_owner", "business_owner"))   # FR-APL1
NEEDS["post_ide_connect"] = _fixed(("developer", "it", "product_owner", "business_owner"))   # FR-IDE2
NEEDS["post_parts"] = _fixed(("developer", "it", "product_owner", "business_owner"))   # FR-PRT1


# The stable line's writes (merged): each signed with the persona its own kernel rule needs.

NEEDS.update({
    "post_data_apply": _fixed(CLEANERS), "post_data_cleanup": HELD, "post_demo_retire": _fixed(DEMO_RETIRERS), "post_destinations_check": _fixed(DELIVERERS),
    "post_destinations_deliver": _fixed(DELIVERERS), "post_publish": _fixed(PUBLISHERS),
    "post_project_archive": _fixed(ARCHIVERS), "post_project_restore": _fixed(ARCHIVERS),
    "post_project_remove": _fixed(ARCHIVERS), "post_project_setup": HELD,
    "post_itdata_check": _fixed(ITD_CHECKERS), "post_itdata_disable": _fixed(ITD_DISABLERS),
    "post_itdata_rotate": _fixed(ITD_REMINDERS),
    # what IT checks (kernel/itops*.py, FR-ITO1): a project's set, the platform's defaults, any assessment, eval sets
    "post_itops_apply": _fixed(ITO_SETTERS), "post_itops_run": _fixed(ITO_SETTERS),
    "post_itops_override": _fixed(ITO_SETTERS), "post_itops_types": _fixed(ITO_SETTERS),
    "post_itops_defaults": _fixed(ITO_DEFAULTERS), "post_itops_assess": _fixed((*ITO_SETTERS, *ITO_ASSESSORS)),
    "post_itops_evalset": _fixed(ITO_EVALSETS),
    "post_suggestion_accept": NEEDS["post_automation"], "post_suggestion_dismiss": NEEDS["post_automation"],
    "post_automation_compose": NEEDS["post_automation"], "post_assessment_cancel": HELD, "post_journey_guide": HELD,
    "post_pick_cancel": HELD, "post_pick_native": HELD, "post_pick_recent": HELD, "put_graph_prefs": HELD,
    "put_view_layouts": HELD, "post_emulators_start": _fixed(("it", "developer")),
    "post_emulators_stop": _fixed(("it", "developer"))})
# Never lost and decision triage (FR-NVL1): a triage's confirm keeps the persona sent (each card is checked against
# who may decide it); Gnomon's enforcement is set by its setters.
NEEDS.update({"post_triage_assume": HELD, "put_harness_enforcement": _fixed(kenf.PLATFORM_SETTERS),
              "put_project_harness_enforcement": _fixed(kenf.PROJECT_SETTERS)})
# Agent operations (FR-AOP1): the AI architect first, or another persona that audits the agents.
NEEDS.update({"post_agent_ops_audit": _fixed(AGENT_AUDITORS), "post_agent_ops_change": _fixed(AGENT_AUDITORS)})
NEEDS["post_agent_ops_price"] = _fixed(AGENT_AUDITORS)     # a model's price (FR-AOP2)
NEEDS["post_dev_seen"] = HELD      # a person's look at the development briefing, in their own persona (FR-DEV1)
# A project's own sources (cockpit/native_routes.py, FR-SRC1): mapping is a mapper's; reading again and importing
# results any persona; running the project's own tests a runner's.
NEEDS.update({name: _fixed(native_sources.MAPPERS) for name in (
    "post_native_map", "post_native_stop", "post_native_use_anyway")})
NEEDS.update({"post_native_read": HELD, "post_native_import": HELD, "post_native_run": _fixed(adopt_stated.RUNNERS)})
NEEDS.update({"post_epic": _fixed(EPIC_WRITERS), "post_epic_link": _fixed(EPIC_WRITERS)})   # epics (FR-S2)
# Enforcement levels per environment (cockpit/enforcement_routes.py, FR-ENF1): those who may set a level.
NEEDS.update({name: _fixed(kenforcement.SETTERS) for name in (
    "put_enforcement", "put_project_enforcement", "post_enforcement_preview")})
# Rihmasto's structure per project (cockpit/structure_routes.py, FR-STR1): those who may set a convention's level.
NEEDS.update({name: _fixed(kstructure.SETTERS) for name in (
    "put_structure", "put_project_structure", "post_structure_preview")})


# Teams and their words (cockpit/team_routes.py, FR-TM1, FR-TM2): IT defines a team and a team's words; IT or a
# project's owner moves a project and sets a project's own words. Working alone the person holds every role.
def _vocab_who(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A vocabulary write by the scope it names: a project's own words, or a team's."""
    return tuple(kvocab_edit.SETTERS["project" if body.get("project") else "team"])


NEEDS.update({"post_team": _fixed(kteams.ADMINS), "put_team": _fixed(kteams.ADMINS),
              "post_project_team": _fixed(kteams.MOVERS), "put_team_vocabulary": _fixed(kvocab_edit.SETTERS["team"]),
              "put_project_vocabulary": _fixed(kvocab_edit.SETTERS["project"]),
              "post_team_undo": lambda f, g, body: tuple(kteams.MOVERS if body.get("project") else kteams.ADMINS),
              "post_teams_preview": lambda f, g, body: tuple(kteams.MOVERS if body.get("project") else kteams.ADMINS),
              "post_vocabulary_undo": _vocab_who, "post_vocabulary_preview": _vocab_who})   # a preview asks for its change's role


def _hitl_answer(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """An ask is answered as the persona it is put to (kernel/hitl.py, FR-HITL1)."""
    from kernel import hitl

    try:
        return (hitl.get(factory.project(groups["pid"]), str(body.get("ask") or ""))["to"]["persona"],)
    except (KeyError, OSError, ValueError):
        return PERSONAS


# People in the loop (cockpit/hitl_routes.py, FR-HITL1): anyone asks, sends and nudges; the persona put to answers.
NEEDS.update({"post_hitl_ask": HELD, "post_hitl_send": HELD, "post_hitl_nudge": HELD, "post_hitl_answer": _hitl_answer,
              "post_hitl_link": _fixed(("product_owner", "business_owner", "it", "compliance")),
              "post_hitl_link_revoke": _fixed(("product_owner", "business_owner", "it", "compliance")),
              "put_hitl_enforcement": _fixed(("business_owner", "product_owner", "compliance", "it")),
              "put_hitl_channels": IT_ONLY})
NEEDS["post_repo_alignment_triage"] = HELD   # the Alignment view's triage, as its decide (FR-ORG1)


def _observe_suggestion(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A guest's suggestion is confirmed as its question is answered (kernel/observe.py, FR-SHR1)."""
    from kernel import observe

    try:
        qid = observe.suggestion(factory, str(body.get("suggestion") or ""))["question"]
    except (KeyError, OSError, ValueError):
        return CARD_DECIDERS["question"]
    return _question(factory, {"pid": groups.get("pid", ""), "qid": qid}, body)


# Observer links (cockpit/observe_routes.py, FR-SHR1): anyone shares their own view, revokes and says where they are.
NEEDS.update({"post_observe_link": HELD, "post_observe_revoke": HELD, "post_observe_presence": HELD,
              "post_observe_suggestion": _observe_suggestion})
# A clear landing and live tasks (cockpit/landing_routes.py, FR-LND1): hiding Start here is anyone's own choice; a task
# is started or handed off by those who work on it, and marked done by those who close it (kernel/task_detail.py).
NEEDS.update({"post_start_here": HELD, "post_task_start": _fixed(ktask.WORKERS),
              "post_task_handoff": _fixed(ktask.WORKERS), "post_task_done": _fixed(ktask.CLOSERS)})


def _assessment_verdict(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """A secret is judged by those who may (kernel/assess_precise.py MARKERS), marked not relevant too (FR-ASP2);
    any other finding not relevant, by anyone (FR-ASP1)."""
    from kernel.assess_precise import MARKERS, judges_secret

    try:
        return MARKERS if judges_secret(factory.project(groups["pid"]), body) else PERSONAS
    except (KeyError, OSError, ValueError, LookupError):
        return PERSONAS


# A precise assessment (cockpit/assess_precise_routes.py, FR-ASP1): a verdict on a finding, and the project's runner.
NEEDS.update({"post_assessment_verdict": _assessment_verdict, "post_assessment_runner": _fixed(adopt_stated.RUNNERS)})


def as_needed(api: Any, name: str, groups: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    """``body`` signed with the persona the write needs, when it asked for that; otherwise as sent."""
    if not body.pop("as_needed", False) or not ksolo.chooses(api.access):
        return body
    pid = groups.get("pid") or "_factory"
    holding = ksolo.held(api.access, api.identity, pid)
    needs = NEEDS.get(name, HELD)
    allowed = holding if needs is HELD else needs(api.factory, groups, body)
    chosen = ksolo.decide_as(allowed, holding, body.get("persona") if isinstance(body.get("persona"), str) else None)
    return body | {"persona": chosen} if chosen else body


def inbox(api: Any, pid: str | None = None) -> dict[str, Any]:
    """Every open card the person may decide in any persona they hold, across the projects they see (one
    project's, with ``pid``), each with the persona its decision will be signed with."""
    from cockpit.server import _factory_label

    projects = [api._project(pid)] if pid else api.factory.projects()
    cards = []
    for p in projects:
        canon = Canon(p)
        holding = ksolo.held(api.access, api.identity, p.pid)
        for c in canon.cards(state="open"):
            persona = ksolo.decide_as(deciders_of(c), holding)
            if persona is None:
                continue
            view = api._card_view(c, canon)
            view.update(project=p.pid, project_title=_factory_label(p.pid, p.meta.get("title", p.pid)),
                        decide_as=persona)
            cards.append(view)
    from kernel.next_order import waiting_on   # cards and asks for any persona held, counted once (FR-NXT1)

    return {"persona": ksolo.EVERY, "cards": cards, "count": len(cards),
            "waiting": waiting_on(api.factory, projects[0] if pid else None, None,
                                  lambda p: ksolo.held(api.access, api.identity, p))}


# Machines are kept by the developer working alone, or IT in a team (kernel/machines.py); an ask, its copy, its
# answer pasted back, its withdrawal and its reply link keep the persona sent (FR-XAG1).
NEEDS.update({"post_machine": _fixed(("developer", "it")), "post_machine_remove": _fixed(("developer", "it"))})
NEEDS["post_reach"] = HELD   # Test connection records nothing; any persona may test (FR-RCH1)
NEEDS.update({name: HELD for name in ("post_ask", "post_ask_copy", "post_ask_answer", "post_ask_withdraw",
                                      "post_ask_link")})

# Per-area registration blocks (F0): each area appends its own entries between its two markers below and
# nowhere else in this file, so areas built side by side merge without conflicts.
# An area's NEEDS entries, one per write route, go in its block.
# >>> health: Health and incidents: checks, causes, the health map
NEEDS["post_check_secret_marks"] = _fixed(("developer", "it", "compliance", "operations", "product_owner"))  # FR-HLT1:
# who judges a secret, as kernel/assess_precise.py MARKERS
# <<< health
# >>> automations: Automations: runs, coverage, suggestions
# FR-AUM1: audit only or apply, set by whoever may have an automation move or watch the work, and IT
NEEDS["put_automations_mode"] = _fixed(("business_owner", "product_owner", "developer", "it", "operations"))
# <<< automations
# >>> signals: the Delivery square's signals and their sources
# FR-SIG1: any persona held connects, reads or stops where its users talk, makes a change from a theme (anyone files a
# change) and marks a signal; it writes Rihmasto's own records only.
NEEDS.update({name: HELD for name in ("post_signal_source", "post_signal_source_read", "post_signal_source_stop",
                                      "post_signal_theme_change", "post_signal_mark")})
# <<< signals
# >>> swarm: the agent swarm: sessions, reach, nudges
NEEDS.update({"post_swarm_nudge": HELD, "post_swarm_withdraw": HELD})   # any persona held nudges an agent (FR-SWM1)
# <<< swarm
# >>> insights: Insights per persona
NEEDS["post_playtest"] = _fixed(("end_user", "product_owner", "developer", "business_owner",
                                 "concept_evaluator"))   # a play-test verdict, signed (FR-INS2)
# <<< insights
# >>> data: Data and context
NEEDS["post_data_sync"] = _fixed(("developer", "it", "operations", "product_owner"))   # sync its code (FR-DAT1)
# <<< data
# >>> graph: the Knowledge graph
NEEDS["post_project_graph_groups"] = HELD   # any persona names a group of the graph's nodes (FR-GRV2)
# <<< graph
# >>> status: project status, board and set-up, the scorecard (F1)
NEEDS["post_project_scan"] = HELD   # any persona may scan: it reads, and writes only Rihmasto's own records (FR-STA1)
NEEDS["post_handoff_link"] = HELD   # who answered a hand-off: said by whoever handed it or follows it
NEEDS["put_models_preset"] = IT_ONLY   # as put_model: Models setup is IT's, or the person working alone
# <<< status
# >>> fixes: fixes and batch apply (F2)
NEEDS["post_fixes_apply"] = HELD   # signed once by any persona; each project's own route checks its own (FR-FIX1)
NEEDS["post_fixes_dismiss"] = HELD   # as apply: each project's own dismiss route checks its own (FR-FIX1)
# related projects (FR-AUM1): joining sets the shared watch, so the personas a watch allows; a dismissal any persona
NEEDS.update({"post_project_group_join": _fixed(tuple(kau.ACTIONS["watch"]["personas"])),
              "post_project_group_dismiss": HELD})
# <<< fixes
# >>> decide: what waits on a decision, and batches on Jobs
# Rihma's proposals: signed once, each item then signed with the persona it needs among those held (FR-DEC1); a stop
# of a running batch keeps the persona sent.
NEEDS.update({"post_decide_apply": HELD, "post_job_batch_cancel": HELD})
# <<< decide
# >>> connect: connected vs needed, IT's one view (FR-CNX1)
NEEDS["post_connect_test"] = HELD   # any persona held tests a connection: one read-only test, its result kept
NEEDS["post_connect_disconnect"] = _fixed(("developer", "it"))   # a person's own tools, or IT (Turn off is IT's)
NEEDS["post_connect_machine"] = _fixed(("developer", "it"))   # as post_machine: the machines list
NEEDS["put_connect_mode"] = _fixed(("it", "developer", "business_owner"))   # audit only or apply
# <<< connect
# >>> context: the coding agents' context: their rules, drift, who reads what
NEEDS["post_agent_rules_record"] = HELD   # any persona: it reads the code and writes Rihmasto's own record (FR-AGR1)
# <<< context
# >>> govern: governance and delivery (FR-GOV1)
NEEDS["post_govern_mode"] = _fixed(("business_owner", "it", "compliance", "developer"))   # as kernel/govern.py SETTERS
NEEDS["post_ledger_anchor"] = _fixed(("compliance", "it", "developer", "operations", "business_owner"))   # ANCHORERS
# <<< govern
# >>> insights-capacity: play-test issues, capacity and shared quotas (FR-INS2-AC-10, FR-F1, FR-QTA1)
NEEDS["post_playtest_issue"] = NEEDS["post_playtest"]   # an issue found in play: whoever records a play-test
NEEDS.update({"post_capacity_mode": IT_ONLY, "post_capacity_quota": IT_ONLY})   # capacity is IT's, or one person's
# <<< insights-capacity
# >>> heal-causes: incidents resolved by cause (FR-HEAL1-AC-14)
NEEDS["post_incidents_cause_resolve"] = HELD   # as post_incident_resolve: any persona held resolves, signed once
# <<< heal-causes
# >>> epics-roles-devbrief: one linked work hierarchy (FR-S2-AC-4..6)
# Accepting or reopening an epic and linking a project's own epic: a product owner or business owner.
NEEDS.update({"post_epic_accept": _fixed(EPIC_WRITERS), "post_epic_reopen": _fixed(EPIC_WRITERS),
              "post_epic_own_link": _fixed(EPIC_WRITERS)})
# <<< epics-roles-devbrief
# >>> teams-remote-access: a team's own settings (FR-TM8), the address others use (FR-RMT1)
# A team's settings are IT's in a team and the person's working alone (kernel/team_settings.py setters); the address
# others use is the developer's or IT's working alone, IT's in a team (kernel/cockpit_address.py editors); its Test
# records nothing.
def _team_settings_setters(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    from kernel import team_settings

    return tuple(team_settings.setters(factory))


def _address_editors(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    from kernel import cockpit_address

    return tuple(cockpit_address.editors(factory))


NEEDS.update({name: _team_settings_setters for name in (
    "post_team_settings_preview", "post_team_settings", "post_team_settings_undo")})
NEEDS["post_reach_address"] = _address_editors
NEEDS["post_reach_address_test"] = _address_editors     # another address than the saved one is theirs to test
# <<< teams-remote-access
# >>> platform-models-folders-integrations: Gnomon's latest, a change's reach, folders no project claims, detected
# integrations (FR-TM3-AC-9/10, FR-PRT1-AC-4, FR-ITD1-AC-9)
NEEDS.update({"post_gnomon_latest_check": HELD, "post_scope_reach": HELD})   # they read: any persona held
NEEDS["post_unclaimed_dismiss"] = _fixed(("developer", "it", "product_owner", "business_owner"))   # as post_parts
NEEDS.update({n: _fixed(("developer", "product_owner", "it")) for n in (   # code vs plan: as declaring on it
    "post_integration_detected_declare", "post_integration_detected_dismiss")})
# <<< platform-models-folders-integrations
# >>> board: the organic board's own work (FR-OBD1)
# A card moved or taken back, the scan's proposals decided or restored, the session hooks set and a person's own lane
# choices: any persona held, as the scan itself (each writes only Rihmasto's own records, signed).
NEEDS.update({name: HELD for name in ("post_board_move", "post_board_unmove", "post_scan_proposals",
                                      "post_scan_proposals_restore", "post_scan_accept", "put_board_hooks",
                                      "put_board_prefs")})
# <<< board
# >>> square-signals-feedback: acting on the Square's signals and themes, a tester's verdict (FR-SGA1)
# Any persona held marks a signal told, reopened or not noise, edits a theme, makes changes from every open theme (anyone
# files a change) and gives a verdict on a fix in a build; each writes Rihmasto's own records only.
NEEDS.update({name: HELD for name in ("post_signal_told", "post_signal_reopen", "post_signal_unmark",
                                      "post_signal_theme_rename", "post_signal_theme_merge", "post_signal_theme_noise",
                                      "post_signal_themes_change_all", "post_try_verdict")})
# <<< square-signals-feedback
# The build areas' NEEDS (C18), each area's in its own block of cockpit/solo_routes_areas.py.
NEEDS.update(__import__("cockpit.solo_routes_areas", fromlist=["NEEDS"]).NEEDS)
