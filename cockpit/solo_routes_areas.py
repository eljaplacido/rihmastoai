"""The build areas' persona needs for their write routes (C18), joined to cockpit/solo_routes.py ``NEEDS``.

Every write route says which personas may make it (see cockpit/solo_routes.py). Each area of the build puts its
routes' entries between its own two markers, for example::

    NEEDS["post_copy_set"] = fixed("developer", "it")     # moving a project's official copy
    NEEDS["post_copy_read"] = HELD                         # Read now: any persona held

With every block empty, NEEDS is what it was.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from kernel.people import PERSONAS

Needs = Callable[[Any, dict[str, str], dict[str, Any]], tuple[str, ...]]


def fixed(*personas: str) -> Needs:
    """A write only these personas make."""
    chosen = tuple(personas)
    return lambda factory, groups, body: chosen


def _any_held(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    """Any persona the person holds: the one sent is kept."""
    return tuple(PERSONAS)


HELD: Needs = _any_held
NEEDS: dict[str, Needs] = {}

# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
NEEDS["post_copy_set"] = fixed("developer", "it")      # moving a project's official copy (machine_copy.MOVERS)
NEEDS["post_copy_read"] = HELD                         # Read now: it reads, and writes only Rihmasto's records
NEEDS["post_machine_probe"] = fixed("developer", "it")   # C14: a registered machine read with this computer's keys
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
NEEDS.update({r: fixed("developer", "it") for r in (   # the kernel narrows to machines.editors (a team: IT)
    "post_devlive_reading", "post_devlive_token", "post_devlive_token_revoke", "post_devlive_import",
    "post_devlive_forget", "post_devlive_folder")})
NEEDS["post_devlive_report"] = HELD    # an agent's own step on this computer (rihma_dev_report): any persona held
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
_DEPLOY_FOLLOWERS = fixed("developer", "it", "operations", "product_owner")   # kernel/deploy_follow.py FOLLOWERS
_CHECK_ENABLERS = fixed("developer", "it", "operations", "compliance", "product_owner")   # kernel/checks ENABLERS
NEEDS.update({"post_deployment": _DEPLOY_FOLLOWERS, "post_deployment_remove": _DEPLOY_FOLLOWERS,
              "post_deployment_check": _CHECK_ENABLERS, "post_deployments_check": _CHECK_ENABLERS})
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
NEEDS["post_cloud_follow"] = HELD      # reads and records only Rihmasto's own records, as post_project_scan
NEEDS.update({n: fixed("developer", "it", "ai_architect", "operations")   # who counts as an agent
              for n in ("post_cloud_identity", "post_cloud_identity_remove", "post_cloud_identity_ignore")})
NEEDS["post_cloud_reply"] = HELD       # a person's own words to the agent, signed
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
# Vetting, reading and pasting: any persona held (each write is signed). Adding or stopping a feed follows its kind
# and scope (kernel/insight_import/feeds.py ``who_may_add``, checked there again); a push token is the machines
# list's editors (a developer or IT working alone, IT in a team).
def _insight_feed(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    from kernel.insight_import import feeds

    project = str(body.get("project") or "") or None
    if groups.get("feed"):
        try:
            got = feeds.get(feeds.holder(factory, project, create=False), groups["feed"])
        except (KeyError, AttributeError):
            return tuple(PERSONAS)
        return feeds.who_may_add(factory, got["kind"], str((got.get("where") or {}).get("address") or ""), project)
    return feeds.who_may_add(factory, str(body.get("kind") or ""), str(body.get("address") or ""), project)


def _editors(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    from kernel import machines

    return machines.editors(factory)


NEEDS.update({name: HELD for name in ("post_insights_accept", "post_insights_dismiss", "post_insights_paste",
                                      "post_insights_route", "post_insight_feed_read")})
NEEDS.update({"post_insight_feed": _insight_feed, "post_insight_feed_stop": _insight_feed,
              "post_insight_token": _editors, "post_insight_token_revoke": _editors})
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
NEEDS.update({r: HELD for r in (                 # any persona held; the kernel's rules on top (FR-ARV1, FR-ARV2)
    "post_agent_review", "post_agent_review_from_change", "post_agent_review_report", "post_agent_review_accept",
    "post_agent_review_dismiss", "post_agent_review_withdraw")})
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
NEEDS["post_conn_test"] = HELD        # a typed connection tested: a read, any persona held; the policy narrows it
NEEDS["post_conn_test_all"] = HELD    # a project's saved connections tested, each read from the records
# <<< conn

# >>> swarmview: the swarm seen whole: standing rules and the attention batch (FR-SWV1-AC-5)
NEEDS.update({"post_swarm_rule": HELD, "post_swarm_rule_remove": HELD, "post_swarm_attention": HELD,
              "post_swarm_rule_platform": HELD, "post_swarm_rule_platform_remove": HELD})   # any persona held
# <<< swarmview

# >>> agent-connect-hooks: pause, resume, re-run, set up, connect any agent; held decisions (FR-SWM2, FR-QRM1)
NEEDS["post_swarm_pause"] = fixed("developer", "it", "operations")     # kernel/agent_hold.py HOLDERS
NEEDS["post_swarm_unpause"] = fixed("developer", "it", "operations")
NEEDS["post_swarm_resume"] = HELD     # a console run: the console's own personas are checked in the kernel
NEEDS["post_swarm_rerun"] = HELD      # the automation's or the check's own persona rules, in the kernel
# <<< agent-connect-hooks
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-XAG2, FR-RMN1, FR-SWM2)
# An inbox token and a pull token are the machines list's editors' (a developer or IT alone, IT in a team; the kernel
# checks again); a hand-off into a session, a nudge sent again and a reply to an agent's answer: any persona held.
NEEDS.update({name: _editors for name in ("post_ask_inbox", "post_ask_inbox_revoke", "post_swarm_pull_token",
                                          "post_swarm_pull_token_revoke")})
NEEDS.update({name: HELD for name in ("post_swarm_handoff", "post_swarm_resend", "post_swarm_reply")})
# <<< w5-agent-delivery-asks
# >>> w5-board: board variants, the external board in step (FR-STA2, FR-XBD1)
NEEDS.update({n: fixed("product_owner", "developer", "it")      # kernel/board_variants.py SETTERS
              for n in ("put_board_variant", "put_board_variant_platform")})
NEEDS.update({n: fixed("developer", "product_owner", "it", "business_owner")     # kernel/board_link.py LINKERS
              for n in ("put_board_link", "post_board_pull", "post_board_sync", "post_board_resolve",
                        "post_board_external_import")})
# <<< w5-board
# >>> pru: readiness, tab compare, evidence controls, understood, where it lives, Cynefin (FR-RDY1, FR-CYN1)
NEEDS.update({r: fixed("developer", "product_owner", "business_owner", "it") for r in (   # readiness_override.SETTERS
    "put_readiness_expectations", "put_project_readiness_expectations", "post_readiness_undo")})
NEEDS["post_cynefin_confirm"] = fixed("developer", "ai_architect", "product_owner", "business_owner", "it",
                                      "operations")                                # kernel/cynefin.py CONFIRMERS
# <<< pru
# >>> context-knowledge-graph: knowledge given to agents, findings filed, own requirements imported (w5)
NEEDS.update({r: fixed(*__import__("kernel.context_knowledge", fromlist=["WRITERS"]).WRITERS) for r in (
    "post_context_knowledge", "post_context_knowledge_retire")})   # a developer, product owner, business owner, IT
NEEDS["post_context_findings_file"] = HELD      # a change filed on Rihmasto, as any change (FR-CTX1-AC-10)
NEEDS["post_own_requirements_import"] = HELD    # the Alignment's accept, as its decide (FR-SRC1-AC-11)
# <<< context-knowledge-graph
# >>> data-review-charts-walkthrough: data re-read and budgets, review since last look, charts' impact, area tours
NEEDS["post_data_material_reread"] = fixed("developer", "it", "operations", "product_owner")   # as post_data_sync
NEEDS["put_data_budgets"] = fixed("it", "operations")   # the home's disk: data_stores.CLEANERS (FR-DAT2-AC-5)
# <<< data-review-charts-walkthrough
# >>> healthacts: Health's acts (FR-HLT2): the checks' enablers, who also judge secret-scan hits; the kernel narrows
_HEALTH_SETTERS = fixed("developer", "it", "compliance", "operations", "product_owner")
NEEDS.update({"post_secret_exclude": _HEALTH_SETTERS, "post_secret_exclude_revoke": _HEALTH_SETTERS,
              "post_check_exclude": _HEALTH_SETTERS, "post_check_repo": _HEALTH_SETTERS,
              "post_checks_run": _HEALTH_SETTERS})
# <<< healthacts
# >>> square-signals-tools: feedback chat, doorbells, webhook sources, Not here (FR-SIG1-AC-11..16)
NEEDS.update({r: fixed("it") for r in ("post_hook_source", "post_hook_source_bind", "post_hook_source_remove",
                                       "put_feedback_chat", "post_signal_doorbell")})
NEEDS["post_signal_find_dismiss"] = HELD
# <<< square-signals-tools
# >>> w5-gft: governance, feedback and teams (FR-RSH1, FR-ITR1, FR-FBL2)
NEEDS["put_research_sources"] = fixed("it", "ai_architect")   # the platform's research sources (EDITORS)
NEEDS["post_research_schedule"] = HELD    # weekly research, an automation the person owns with any persona held
NEEDS["post_telegram_reply_accept"] = HELD    # the ask's own persona answers: kernel/hitl.py refuses any other
NEEDS["post_feedback_loop_batch"] = HELD      # several feedback items moved together, signed by the person (FR-FBL2)
# <<< w5-gft
# >>> w5-aia: the first notification channel (FR-NOT1)
NEEDS.update({r: fixed("it") for r in ("post_notify_channel", "post_notify_channel_test", "post_notify_switch")})
# <<< w5-aia
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
def _promoters(factory: Any, groups: dict[str, str], body: dict[str, Any]) -> tuple[str, ...]:
    from kernel.model_versions import PROMOTERS

    return tuple(PROMOTERS.get(str(body.get("to") or ""), PROMOTERS["staging"]))


_mv = __import__("kernel.model_versions", fromlist=["REGISTRARS"])
NEEDS.update({"post_maintain_enter": fixed(*__import__("kernel.maintain_stage", fromlist=["MOVERS"]).MOVERS),
              "post_project_retire": fixed(*__import__("kernel.stage8", fromlist=["RETIRERS"]).RETIRERS),
              "post_incident_cause": HELD,        # a hypothesis, signed: any persona held
              "post_claim_check": HELD,           # it reads the records and writes nothing
              "post_model_version_register": fixed(*_mv.REGISTRARS), "post_model_version_promote": _promoters,
              "post_model_version_rollback": fixed(*_mv.ROLLERS), "post_model_version_measure": fixed(*_mv.MEASURERS),
              "post_model_drift_check": fixed(*__import__("kernel.model_drift", fromlist=["CHECKERS"]).CHECKERS)})
# <<< smc
