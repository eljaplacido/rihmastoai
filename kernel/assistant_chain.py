"""The by-rule answerers Ask Rihma tries first, in order, before the map of areas (kernel/assistant.py ask).

Each answerer returns an answer when the question is its own, or None. Kept here so the assistant's ask() stays
small as features add answerers: a new one is a line in ``first``.

Two answerers take the owner's "consult Claude Code on how to sync with Rihmasto and what to monitor": the agent
channel (FR-CHN2) posts a request to a coding agent, and the sync plan (FR-LND2) says from the records how to keep
that agent in sync and what to watch. In Ask Rihma, a question that names a coding agent and asks both how to sync
and what to monitor is the plan's: Rihma has that answer itself, each step a button, and nothing is written. Any
other request to a coding agent ("ask Claude Code how we should sync") is posted to it; in the channel panel every
request goes to the agent.
"""
from __future__ import annotations

import re
from typing import Any

from kernel import agent_rules_chat as agent_rules_q
from kernel import agent_sync_chat as sync_plan_q
from kernel import agentops_chat as agentops_q
from kernel import (
    alignment_triage_chat,
    archived_state,
    feedback_loop_chat,
    health_chat,
    hitl_chat,
    ide_chat,
    model_fix_chat,
    models_chat,
    neverlost_chat,
    observe_chat,
    scaling_chat,
    scope_reach_chat,
    start_here_chat,
    swarm_chat,
    unclaimed_chat,
)
from kernel import ask_do as do_q
from kernel import ask_do_verbs as verbs_q
from kernel import ask_state as state_q
from kernel import asks_chat as asks_q
from kernel import assess_headline as assess_q
from kernel import (
    assistant_chain_aia as aia_q,  # w5-aia: a GPU, a channel, a run traced, uptime (wave 5)
)
from kernel import automation_chat as automation_q
from kernel import board_chat as board_q
from kernel import channel_consult_chat as consult_q
from kernel import choices_chat as choices_q
from kernel import ci_history_chat as ci_history_q
from kernel import connect_chat as connect_q
from kernel import context_explain as explain_q
from kernel import data_chat as data_q
from kernel import decide_chat as decide_q
from kernel import devask as dev_q
from kernel import epic_acts_chat as epic_acts_q
from kernel import epic_chat as epic_q
from kernel import fixes_dismiss as dismiss_q
from kernel import govern_chat as govern_q
from kernel import graph_chat as graph_map_q
from kernel import handoff_chat as handoff_q
from kernel import health_more_chat as health_more_q
from kernel import incident_causes_chat as causes_q
from kernel import insights_chat as insights_q
from kernel import insights_matrix_chat as matrix_q
from kernel import insights_since_chat as since_q
from kernel import itdata_chat as itdata_q
from kernel import itops_chat as itops_q
from kernel import knowledge_chat as knowledge_q
from kernel import map_chat as map_attention_q
from kernel import mycelium_chat as live_map_q
from kernel import native_chat as native_q
from kernel import parity_chat as parity_q
from kernel import portfolio_chat as portfolio_q
from kernel import project_groups_chat as groups_q
from kernel import remote_access_chat as remote_access_q
from kernel import roles_chat as roles_q
from kernel import runner_chat as runner_q
from kernel import signals_chat as signals_q
from kernel import status_chat as status_q
from kernel import structure_chat as structure_q
from kernel import sync_alerts_chat as sync_alerts_q
from kernel import team_settings_chat as team_settings_q
from kernel import teams_chat as teams_q
from kernel import upstream_chat as upstream_q
from kernel import wip_chat as wip_q
from kernel.agentobs import ask as agentobs_q
from kernel.gnomon_posture import ask as gnomon_posture_q

MONITOR = re.compile(r"\b(?:monitor\w*|what to watch|keep track)\b", re.IGNORECASE)


def sync_plan(factory: Any, question: str, project: Any) -> dict | None:
    """The sync plan when the question names a coding agent and asks how to sync it and what to monitor."""
    if not MONITOR.search(question or ""):
        return None
    return sync_plan_q.answer(factory, project, question)


def first(factory: Any, question: str, project: Any, persona: str, view: str | None,
          holding: tuple[str, ...] | None = None, person: str | None = None) -> dict | None:
    """The first by-rule answer to the question, or None when none of these answerers takes it. An alignment item's
    triage (FR-ORG1) answers whatever is asked on the Alignment view; elsewhere it is beside the answer it shares.
    ``person``: who asks, for an answerer that puts a read on record with them (a check on another machine)."""
    if str(question or "").lstrip().startswith("[UI focus"):
        return None
    triage = alignment_triage_chat.answer(factory, project, question, view, persona)   # alignment items (FR-ORG1)
    if triage and view == "align":
        return triage
    own = _own(factory, question, project, persona, view, holding, person)
    if own and triage and "align_triage" in triage:     # both read it: its answer, the triage's proposals beside
        return own | {"align_triage": triage["align_triage"], "propose": [*own.get("propose", []), *triage["propose"]]}
    return own or triage


def by_area(factory: Any, project: Any, question: str, view: str | None, persona: str,
            person: str | None) -> dict | None:
    """Ask Rihma's answers by rule for a failing model endpoint, a coding agent as the model, observer links, never
    lost, Start here, development and people in the loop, in that order."""
    if str(question or "").lstrip().startswith("[UI focus"):
        return None
    answerers = (
        lambda: model_fix_chat.answer(factory, question, persona),   # a failing model endpoint, fixed (FR-MDL1)
        lambda: models_chat.answer(question, persona),   # "use Claude Code as the model": Models setup (FR-SET1)
        lambda: health_chat.answer(factory, question, project, persona),   # health, failures, checks (FR-CHK1)
        lambda: observe_chat.answer(factory, question, project, persona, person),   # observer links (FR-SHR1)
        lambda: neverlost_chat.answer(factory, project, question, view, persona),   # why, triage, who (FR-NVL1)
        lambda: start_here_chat.answer(factory, project, question, persona, person),   # start here, a task (FR-LND1)
        lambda: feedback_loop_chat.answer(factory, question, project, persona, person, view),   # feedback (FBL1)
        lambda: ide_chat.answer(factory, question, project, persona),   # connect Claude Code or Cursor (FR-IDE2)
        lambda: map_attention_q.answer(factory, question, project, persona),   # the map's needs you, across (LMP1)
        lambda: swarm_chat.answer(factory, question, project, persona),   # the agent swarm, nudges (FR-SWM1)
        lambda: handoff_q.answer(project, question),   # "hand off ...": the hand-off dialog, their place (FR-BRG1)
        lambda: dev_q.answer(factory, project, question, person=person, persona=persona),   # development (FR-DEV1)
        lambda: epic_q.answer(factory, project, question, persona),   # epics and what they hold (FR-S2)
        lambda: hitl_chat.answer(factory, question, project, persona),   # people in the loop (FR-HITL1)
    )
    for answer in answerers:
        about = answer()
        if about:   # the same test as ``a or b`` before
            return about
    return None


def agentops_first(factory: Any, question: str, project: Any, persona: str,
                   holding: tuple[str, ...] | None) -> dict | None:
    """Agent operations before a goal plan takes "run the optimise audit" (FR-AOP3); a question about the IDE agents'
    sessions is still the agent observability hub's first."""
    return None if agentobs_q.asks(question) else agentops_q.answer(factory, question, project, persona,
                                                                    holding=holding)


def _w5_early(factory: Any, question: str, project: Any, persona: str, view: str | None,
              person: str | None = None) -> tuple[Any, ...]:
    """Wave-5 answerers slotted after the build areas and before causes/since."""
    return (
        # >>> agent-connect-hooks: the swarm's controls; held decisions, the guard, the DEO (FR-SWM2, FR-QRM1)
        lambda: __import__("kernel.swarm_ops_chat", fromlist=["x"]).either(factory, question, project, persona, person),
        # <<< agent-connect-hooks
        # >>> w5-agent-delivery-asks: who holds a task, a hand-off's steps, into a session, inboxes, remote hooks
        lambda: __import__("kernel.agent_delivery_chat", fromlist=["answer"]).answer(
            factory, question, project, persona),
        # <<< w5-agent-delivery-asks
        # >>> data-review-charts-walkthrough: re-read and budgets, review since last look, charts' impact, area tours
        lambda: __import__("kernel.review_chat", fromlist=["chain"]).chain(  # review, budgets, charts (REV2, DAT2)
            factory, question, project, persona, person),                    # and what a chart means (VIZ2)
        # <<< data-review-charts-walkthrough
        # >>> square-signals-tools: the nature-inspired features explained, en and fi (FR-NAT1)
        lambda: __import__("kernel.organisms_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< square-signals-tools
        # >>> w5-gft: view clarity, research, the risk matrix, Telegram replies (FR-CLR1, FR-RSH1, FR-ITR1)
        lambda: __import__("kernel.gft_chat", fromlist=["answer"]).answer(factory, question, project, persona, view),
        # <<< w5-gft
        lambda: aia_q.answer(factory, question, project, persona),   # w5-aia: GPU, channel, traces, uptime
        # smc: stage 8, model versions and the causal layer (kernel/smc_chat.py)
        lambda: __import__("kernel.smc_chat", fromlist=["answer"]).answer(factory, question, project, persona),
    )


def _early(factory: Any, question: str, project: Any, persona: str, view: str | None,
           holding: tuple[str, ...] | None, person: str | None = None) -> tuple[Any, ...]:
    """The answerers up to decisions waiting, in order (the build areas' slots among them, C10)."""
    return (
        lambda: archived_state.answer(factory, question, project, persona),   # archived: says so first (SWO1)
        lambda: dismiss_q.answer(factory, question, project, persona),   # stop suggesting X, everywhere (FR-FIX1)
        lambda: __import__("kernel.context_more_chat", fromlist=["answer"]).answer(   # knowledge given to agents,
            factory, question, project, persona),   # findings filed, capture, own requirements (CTX1, CAP1, SRC1)
        lambda: groups_q.answer(factory, question, project, persona),   # related projects, one watch (FR-AUM1)
        lambda: ci_history_q.answer(factory, question, project, persona),   # CI over time (FR-AUM1)
        lambda: epic_acts_q.first(factory, question, project, persona),   # accept E-2, own epics (FR-S2-AC-4..6)
        lambda: roles_q.answer(factory, question, project, persona),   # do first, goals, links (FR-ROL1)
        lambda: scope_reach_chat.answer(factory, question, project, persona),   # Gnomon latest, reach (TM3)
        lambda: unclaimed_chat.answer(factory, question, project, persona),   # folders no project claims (PRT1)
        lambda: __import__("kernel.swarm_more_chat", fromlist=["early"]).early(  # swarm view (FR-SWV1, FR-SWM2)
            factory, question, project, persona),
        lambda: board_q.answer(factory, question, project, persona),   # the Board's own work: move, proposals (OBD1)
        # >>> w5-board: board variants, disciplines, the external board in step (FR-STA2, FR-XBD1, STA1-AC-18)
        lambda: __import__("kernel.board_extra_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< w5-board
        lambda: sync_alerts_q.answer(factory, question, project, persona),   # live sync alerts per project (SAL1)
        lambda: health_more_q.answer(factory, question, project, persona),   # what the secret scan read (SCV1)
        # >>> insights-capacity: role lenses, judgement, attention, the fix queue, capacity (INS2, JDG1, STA1, F1)
        lambda: __import__("kernel.insights_capacity_chat", fromlist=["answer"]).answer(factory, question, project,
                                                                                       persona),
        # <<< insights-capacity
        lambda: portfolio_q.answer(factory, question, project, persona),   # the portfolio, worst first (PFL1)
        # Each build area's answerer goes in its slot (C10): one lambda importing locally, for example
        # lambda: __import__("kernel.x_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
        lambda: __import__("kernel.machine_copy_chat", fromlist=["answer"]).answer(factory, question, project,
                                                                                  persona, person),   # where it lives
        # <<< mch
        lambda: upstream_q.answer(factory, question, project, persona),   # is its code up to date, from where (RPJ1)
        # >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
        lambda: __import__("kernel.cloud_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< cld

        # >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
        lambda: __import__("kernel.agent_review_chat",       # agent reviews, the brief's tests (ARV1, BTC1)
                           fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< rev

        # >>> run: following existing deployments (FR-DPL1..3)
        lambda: __import__("kernel.deploy_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< run

        # >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
        lambda: __import__("kernel.conn_test_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< conn
        *_w5_early(factory, question, project, persona, view, person),
        *_early_tail(factory, question, project, persona, holding, person),
    )


def _early_tail(factory: Any, question: str, project: Any, persona: str,
                holding: tuple[str, ...] | None, person: str | None = None) -> tuple[Any, ...]:
    """The tail of _early, up to decisions waiting, in order."""
    return (
        lambda: causes_q.answer(factory, question, project, persona),   # incidents by cause, resolved together (HEAL1)
        lambda: since_q.answer(factory, question, project, persona),   # since the last assessment (INS2-AC-7)
        lambda: matrix_q.answer(factory, question, project, persona),   # now vs should by perspective (INS2-AC-2)
        lambda: remote_access_q.answer(factory, question, project, persona, holding),   # from another device (RMT1)
        lambda: team_settings_q.answer(factory, question, project, persona, holding),   # a team's settings (TM8)
        lambda: parity_q.answer(factory, question, project, persona),   # what was only Take me there (SET1-AC-11)
        lambda: scaling_chat.answer(factory, question, project, persona),   # beyond one machine, by real state
        lambda: runner_q.answer(factory, question, project, persona),   # where its tests run, the record (TRN1)
        lambda: status_q._scan_more(factory, question, project, persona, person),   # questions, readiness, missing (STA1)
        lambda: do_q.answer(factory, question, project, persona),   # a request the cockpit does by a click (ASK1)
        lambda: verbs_q.answer(factory, question, project, persona),   # more of them, in their own words (ASK1)
        lambda: state_q.answer(factory, question, project, persona),   # how it stands, from the records (ASK1)
        lambda: live_map_q.answer(factory, question, project, persona),   # the Live map: what needs you (LMP1)
        lambda: graph_map_q.first(factory, question, project, persona),   # the map: clusters, coverage, gaps (GRV2)
        lambda: status_q.answer(factory, question, project, persona, person),   # scan, status, board, presets (FR-STA1)
        lambda: automation_q.answer(factory, question, project, persona),   # what runs where, a run traced (AUM1)
        lambda: decide_q.answer(factory, question, project, persona, holding),   # decisions waiting, batches (DEC1)
    )


def _late(factory: Any, question: str, project: Any, persona: str, view: str | None,
          holding: tuple[str, ...] | None, person: str | None = None) -> tuple[Any, ...]:
    """The answerers after decisions waiting, in order."""
    return (
        lambda: ide_chat.answer(factory, question, project, persona) if ide_chat.asks(question) else None,   # IDE2
        # >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
        lambda: __import__("kernel.insight_import.chat", fromlist=["answer"]).answer(  # from elsewhere (INS3)
            factory, question, project, persona),
        # <<< ins
        lambda: insights_q.answer(factory, question, project, persona),   # lenses, play-test, infra (FR-INS2)
        lambda: choices_q.answer(factory, question, project, persona),   # posture, weights, maturity (CHG1-AC-14)
        lambda: gnomon_posture_q.answer(factory, question, project, persona),   # Gnomon posture (FR-GNP1)
        lambda: assess_q.answer(factory, question, project, persona, view=view),   # the assessment (FR-ASP1)
        lambda: govern_q.answer(factory, question, project, persona),   # governance and delivery (FR-GOV1)
        # >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
        lambda: __import__("kernel.devlive_chat", fromlist=["answer"]).answer(factory, question, project, persona),
        # <<< dev
        lambda: sync_plan(factory, question, project),   # how to sync a named agent and what to monitor (FR-LND2)
        lambda: agent_rules_q.answer(factory, question, project, persona),   # agents' rules, who did what (AGR1)
        lambda: asks_q.answer(factory, question, project, persona),   # agents on machines, reach (XAG1)
        lambda: consult_q.answer(factory, project, question, persona),   # ask a coding agent, sync (FR-CHN2)
        lambda: agentops_first(factory, question, project, persona, holding),   # the optimise audit (FR-AOP3)
        lambda: signals_q.answer(factory, question, project, persona),   # where users talk, what they say (SIG1)
        lambda: connect_q.answer(factory, question, project, persona),   # connected vs needed, prices (FR-CNX1)
        lambda: itdata_q.answer(factory, question, project, persona),   # integrations and data (FR-ITD1)
        lambda: explain_q.answer(factory, question, project, persona, view),   # each card, why for you (DAT1-9)
        lambda: knowledge_q.answer(factory, question, project, persona),   # what agents know, drift, depth (CTX2)
        lambda: data_q.answer(factory, question, project, persona),   # data sources, trails, disk (FR-DAT1)
        lambda: itops_q.answer(factory, question, project, persona),   # what IT checks (FR-ITO1)
        lambda: native_q.answer(factory, question, project, persona),   # its own sources (FR-SRC1)
        lambda: wip_q.answer(factory, question, project, persona),   # its work in progress (FR-WIP1)
        lambda: structure_q.answer(factory, question, project, persona, holding=holding),   # its structure (FR-STR1)
        lambda: teams_q.answer(factory, question, project, persona, holding=holding),   # teams, words, scope (FR-TM1)
    )


def _own(factory: Any, question: str, project: Any, persona: str, view: str | None,
         holding: tuple[str, ...] | None, person: str | None = None) -> dict | None:
    args = (factory, question, project, persona, view, holding, person)
    for answer in (*_early(*args), *_late(*args)):
        about = answer()
        if about:   # the same test as ``about or ...`` in ask()
            return about
    return None
