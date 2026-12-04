"""The operations that were only Take me there (FR-SET1-AC-11): each control's signed route, offered in Ask Rihma.

The owner (2026-11-24): "make sure that when you know how it happens I can also do it on a UIX level or by agent
request on chat." These controls had a signed cockpit route but Ask Rihma could only open the place. Each is an
operation here, registered in kernel/assistant_ops.py like every other: its route (method and path), the arguments
it needs and what it sends, and the control of the map that does the same by hand. kernel/parity_chat.py reads the
plain words into these operations; the person confirms, and the cockpit sends the call signed with their name.

``WHO`` says whose act an operation is, by the same rules as its route, so a proposal is never offered to a persona
the route would refuse: People and access is IT's, the autonomy cap and the modules have their setters. The routes
check everything again on Confirm, as for a click.
"""

from __future__ import annotations

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    # a project's own run: autonomy, tracking, the autopilot and its delegations, its settings and its step
    "set_autonomy": ("Set the project's autonomy cap", "PUT", "/api/projects/{pid}/autonomy", ("level",),
                     ("level", "reason"), "autonomy"),
    "set_tracking": ("Set the checkpoints and the budget", "PUT", "/api/projects/{pid}/tracking", (),
                     ("checkpoints", "hold", "due", "budget", "currency"), "track_settings"),
    "look_checkpoint": ("Record your look at a checkpoint", "POST", "/api/projects/{pid}/checkpoints/{stage}/look",
                        ("stage",), ("note",), "checkpoint_look"),
    "start_autopilot": ("Start the autopilot", "POST", "/api/projects/{pid}/autopilot", ("until", "kinds"),
                        ("until", "kinds", "reason"), "autopilot_start"),
    "revoke_delegation": ("Revoke a delegation", "POST", "/api/projects/{pid}/delegations/{delegation}/revoke",
                          ("delegation",), ("reason",), "revoke_delegation"),
    "rewind_project": ("Go back a step", "POST", "/api/projects/{pid}/rewind", ("to",), ("to", "reason"),
                       "rewind_project"),
    "change_settings": ("Change the project's settings", "PUT", "/api/projects/{pid}/settings", (),
                        ("maturity", "mode", "build_without_waiting", "reason"), "build_without_waiting"),
    "choose_outputs": ("Choose the outputs", "PUT", "/api/projects/{pid}/outputs", ("targets",), ("targets", "reason"),
                       "choose_outputs"),
    "set_modules": ("Change the project's modules", "PUT", "/api/projects/{pid}/modules", ("modules",),
                    ("modules", "reason"), "modules"),
    "enable_agent_sessions": ("Turn on Agent sessions for the project", "PUT", "/api/projects/{pid}/modules",
                              ("modules",), ("modules", "reason"), "agent_sessions_enable"),
    "choose_road": ("Choose the project's paved road", "PUT", "/api/projects/{pid}/road", ("road",),
                    ("road", "workload"), "choose_road"),
    "set_console_settings": ("Change the console's settings", "PUT", "/api/projects/{pid}/console/settings", (),
                             ("personas", "commands"), "console_settings"),
    "hide_start_here": ("Hide or show Start here for you", "POST", "/api/projects/{pid}/start-here", ("hide",),
                        ("hide",), "start_here_hide"),
    # judgements made beside what they judge, now proposed with what they judge
    "file_assessment_changes": ("File assessment findings as changes", "POST", "/api/projects/{pid}/assessment/changes",
                                ("findings",), ("findings", "version", "as"), "assessment_changes"),
    "cancel_assessment": ("Cancel the running assessment", "POST", "/api/projects/{pid}/assessment/cancel", (), (),
                          "cancel_assessment"),
    "decide_alignment": ("Accept or reject alignment items", "POST", "/api/projects/{pid}/repo-alignment/decide",
                         ("items", "verdict"), ("items", "verdict", "reason"), "align_decide"),
    "mark_reviewed": ("Mark review items as seen", "POST", "/api/review/mark", ("items",), ("items", "note"),
                      "review_mark"),
    "set_review_digest": ("Set your morning digest", "PUT", "/api/review/digest", (),
                          ("subscription", "at", "days", "tz", "off"), "review_digest"),
    "settle_channel_proposal": ("Confirm or reject an agent's proposed answer", "POST",
                                "/api/projects/{pid}/channel/{message}/settle", ("message", "verdict"),
                                ("verdict", "note"), "channel_settle"),
    "mark_dev_seen": ("Mark the development briefing read", "POST", "/api/projects/{pid}/dev/seen", (), (),
                      "dev_seen"),
    "set_enforcement": ("Gnomon enforces, or an opt-out with its reason", "PUT",
                        "/api/projects/{pid}/harness-enforcement", ("on",), ("on", "reason"), "enforcement_set"),
    "set_enforcement_repo": ("Name the repository to read for enforcement", "PUT", "/api/projects/{pid}/enforcement",
                             ("repo",), ("repo",), "enforcement_repo"),
    # runners, automations, roads and the agent hub
    "set_runner": ("Choose a runner", "PUT", "/api/runners/{role}", ("role", "runner"),
                   ("runner", "project", "reason"), "runners_set"),
    "edit_automation": ("Change an automation", "PUT", "/api/automations/{automation_id}", ("automation_id",
                                                                                            "automation"),
                        ("automation",), "automations_edit"),
    "map_agent_sessions": ("Map the project to the agent hub's project", "POST",
                           "/api/projects/{pid}/agent-sessions/map", ("hub_project",), ("hub_project", "how", "reason"),
                           "agent_sessions_map"),
    "snapshot_agent_sessions": ("Record what the agent hub shows", "POST", "/api/projects/{pid}/agent-sessions/snapsho"
                                                                           "t",
                                (), (), "agent_sessions_snapshot"),
    "eval_finding_change": ("Make an eval finding a change", "POST",
                            "/api/projects/{pid}/evals/findings/{eval_finding}/change", ("eval_finding",), (),
                            "evals_make_change"),
    "run_role_evals": ("Compare models for a role", "POST", "/api/evals/roles/run", (), ("role", "for_project"),
                       "evals_roles_run"),
    "revoke_embed": ("Revoke an embed", "POST", "/api/embeds/{embed}/revoke", ("embed",), (), "revoke_embed"),
    "apply_cleanup": ("Apply a data clean-up", "POST", "/api/data/cleanup/{cleanup}/apply", ("cleanup",), (),
                      "data_apply"),
    # a demo marker left in a home that holds projects of its own: demo.json kept as demo.retired.json (FR-AOP3)
    "retire_demo_marker": ("Retire the leftover demo marker", "POST", "/api/data/demo-marker/retire", (), (),
                           "data_demo_retire"),
    # self-healing (FR-HEAL1): a person's judgement, proposed with the evidence summary
    "settle_feedback": ("Approve or reject a feedback proposal", "POST", "/api/feedback/{feedback_proposal}/settle",
                        ("feedback_proposal", "verdict"), ("verdict", "text"), "approve_feedback"),
    "approve_remedy": ("Approve a remedy", "POST", "/api/remedies/{remedy}/approve", ("remedy",), (),
                       "approve_remedy"),
    "retire_remedy": ("Retire a remedy", "POST", "/api/remedies/{remedy}/retire", ("remedy",), ("reason",),
                      "retire_remedy"),
    "resolve_incident": ("Mark an incident fixed", "POST", "/api/incidents/{incident}/resolve", ("incident",),
                         ("how", "note"), "resolve_incident"),
    "prepare_fix": ("Prepare the fix through the gate", "POST", "/api/incidents/{incident}/fix", ("incident",), (),
                    "prepare_fix"),
    "open_fix_pr": ("Approve the fix and open its pull request", "POST", "/api/fixes/{fix}/pr", ("fix", "approve"),
                    ("approve",), "open_pr"),
    # People and access (FR-PPL1): IT's
    "set_people_role": ("Set a person's personas on one project", "POST", "/api/people/roles",
                        ("project", "user", "personas"), ("project", "user", "personas"), "people_role"),
    "set_user_active": ("Deactivate or activate a user", "PUT", "/api/people/users/{user}", ("user", "active"),
                        ("active",), "people_deactivate"),
    "set_people_views": ("Keep pages from a persona", "PUT", "/api/people/views", ("to",), ("to", "hidden"),
                         "people_views"),
    "fetch_idp_keys": ("Fetch the identity provider's public keys", "POST", "/api/people/keys", ("fetch",), ("fetch",),
                       "people_keys"),
}

PEOPLE = ("set_people_role", "set_user_active", "set_people_views", "fetch_idp_keys")


# Operations whose route refuses by a persona rule of its own: offered only to those personas, so Confirm is never
# refused after the proposal (each was found by tools/write_sweep.py pressing it as the first persona its check let).
RULED = {"create_epic": "epics:DECIDERS", "link_epic": "epics:DECIDERS", "hitl_link": "hitl_links:CREATORS",
         "hitl_enforce": "hitl:SETTERS", "revoke_embed": "embeds:CREATORS", "hitl_revoke": "hitl_links:CREATORS",
         "choose_road": "road_settings:DECIDERS", "retire_demo_marker": "demo_home:RETIRERS"}


def who(op: str) -> tuple[str, ...] | None:
    """The personas whose act the operation is, by its route's own rule; None when only the route decides."""
    if op in PEOPLE:
        from kernel.team import ADMINS

        return tuple(ADMINS)
    if op == "set_autonomy":
        from kernel.autonomy import SETTERS

        return tuple(SETTERS)
    if op in ("set_modules", "enable_agent_sessions"):
        from kernel.modules import SETTERS as MODULE_SETTERS

        return tuple(MODULE_SETTERS)
    if op == "choose_outputs":
        from kernel.outputs import CHOOSERS

        return tuple(CHOOSERS)
    if op in ("change_settings", "rewind_project"):
        from kernel.rewind import CHANGERS

        return tuple(CHANGERS)
    if op == "set_posture":
        from kernel.posture import SETTERS as POSTURE_SETTERS

        return tuple(POSTURE_SETTERS)
    if op in RULED:      # the route's own persona rule, found by the write sweep (tools/write_sweep.py, FR-SWP1)
        module, name = RULED[op].split(":")
        return tuple(getattr(__import__(f"kernel.{module}", fromlist=[name]), name))
    return None


def refused(op: str, persona: str | None) -> str | None:
    """Why the persona may not confirm the operation, with whose act it is; None when it may."""
    allowed = who(op)
    if allowed is None or not persona or persona in allowed:
        return None
    names = " or ".join(w.replace("_", " ") for w in allowed)
    return (f"that is for the {names} persona, not {persona.replace('_', ' ')}: switch persona in the person chip, "
            "or ask one of them")
