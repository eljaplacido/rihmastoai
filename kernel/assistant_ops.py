"""Ask Rihma's ``act`` proposals (FR-SET1): one cockpit write a person confirms, named by its operation.

The owner (2026-11-24): "when you know how it happens I can also do it on a UIX level or by agent request on chat."
The assistant's first actions (decide, answer, pause...) each have their own shape (kernel/assistant_rules.py
``ACTIONS``). Every other write the cockpit makes by a click is offered here as an **operation**: its cockpit
route (method and path), the arguments it needs, what it sends, and the control of the map (cockpit/ui_map.json)
that does the same by hand. A proposal ``act(op, ...)`` is checked here (``check``): the operation exists, its
arguments are given and plain, and the project it acts on exists and is not archived (but for restoring and
removing). The check fills the proposal's ``call`` (method, path, body) from the table, never from the words of a
model, so the cockpit's Confirm sends exactly that request, signed by the person who confirms it.

Nothing here writes. The routes behind each operation check everything again, as for a click.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "archive_project": ("Archive the project", "POST", "/api/projects/{pid}/archive", (), ("reason",),
                        "archive_project"),
    "restore_project": ("Restore the project", "POST", "/api/projects/{pid}/restore", (), (), "restore_project"),
    "remove_project": ("Remove the project for good (its records are exported first)", "POST",
                       "/api/projects/{pid}/remove", ("confirm",), ("confirm",), "remove_project"),
    "setup_step": ("Set up", "POST", "/api/projects/{pid}/setup/{item}", ("item",), ("suggestion",), "setup_do"),
    "accept_suggestion": ("Set up a suggested automation", "POST",
                          "/api/projects/{pid}/automation-suggestions/{suggestion}/accept", ("suggestion",), (),
                          "automations_suggest_accept"),
    "dismiss_suggestion": ("Dismiss a suggested automation", "POST",
                           "/api/projects/{pid}/automation-suggestions/{suggestion}/dismiss", ("suggestion",), (),
                           "automations_suggest_dismiss"),
    "add_automation": ("Set up the automation", "POST", "/api/automations", ("automation",), ("automation",),
                       "automations_describe"),
    "pause_automation": ("Pause an automation", "POST", "/api/automations/{automation_id}/pause",
                         ("automation_id",), ("reason",), "automations_pause"),
    "resume_automation": ("Resume an automation", "POST", "/api/automations/{automation_id}/resume",
                          ("automation_id",), (), "automations_resume"),
    "remove_automation": ("Remove an automation", "POST", "/api/automations/{automation_id}/remove",
                          ("automation_id",), (), "automations_remove"),
    "run_automation": ("Run an automation now", "POST", "/api/automations/{automation_id}/run", ("automation_id",),
                       (), "automations_run"),
    "dry_run_automation": ("Dry-run an automation", "POST", "/api/automations/{automation_id}/dry-run",
                           ("automation_id",), (), "automations_dry_run"),
    "set_tags": ("Set the project's tags", "PUT", "/api/projects/{pid}/tags", ("tags",), ("tags",),
                 "automations_tags"),
    "enable_check": ("Enable a check", "POST", "/api/projects/{pid}/checks/{check}/enable", ("check",), ("every",),
                     "health_enable"),
    "disable_check": ("Disable a check", "POST", "/api/projects/{pid}/checks/{check}/disable", ("check",), (),
                      "health_disable"),
    "run_check": ("Run a check now", "POST", "/api/projects/{pid}/checks/{check}/run", ("check",), (), "health_run"),
    "align_scan": ("Read the repository for alignment", "POST", "/api/projects/{pid}/repo-alignment/scan", (), (),
                   "align_scan"),
    "review_done": ("Mark the review done", "POST", "/api/review/done", (), ("project",), "mark_all_reviewed"),
    "build_outputs": ("Build the chosen outputs", "POST", "/api/projects/{pid}/outputs/build", (), (),
                      "build_outputs"),
    "build_pack": ("Build the capability pack", "POST", "/api/projects/{pid}/pack/build", (), (), "build_pack"),
    "run_assessment": ("Assess the project now", "POST", "/api/projects/{pid}/assessment", (), (),
                       "run_assessment"),
    # a precise assessment (FR-ASP1): a finding not relevant here, a secret judged, the project's own runner mapped
    "dismiss_finding": ("Mark a finding not relevant to this project", "POST", "/api/projects/{pid}/assessment/verdict",
                        ("finding", "verdict"), ("finding", "verdict", "reason", "also"),
                        "assessment_not_relevant"),     # relevant again needs no reason; not relevant, the kernel asks
    "mark_secret": ("Mark a secret finding a fixture, or confirm it real", "POST",
                    "/api/projects/{pid}/assessment/verdict", ("finding", "verdict"), ("finding", "verdict", "reason"),
                    "assessment_secret_mark"),
    "map_runner": ("Map the project's own test runner", "POST", "/api/projects/{pid}/assessment/runner", ("command",),
                   ("command", "results", "note", "roots", "cwd", "runs"), "assessment_runner_map"),
    "stop_autopilot": ("Stop the autopilot", "POST", "/api/projects/{pid}/autopilot/stop", (), ("reason",),
                       "autopilot_stop"),
    "pause_channel": ("Pause the agent channel", "POST", "/api/projects/{pid}/channel/pause", (), ("reason",),
                      "channel_pause"),
    "ask_agent": ("Ask a coding agent in the agent channel", "POST", "/api/projects/{pid}/channel", ("text",),
                  ("text",), "channel_post"),    # Rihma puts the question to the agent (FR-CHN2)
    "log_signal": ("Log a signal on the delivery square", "POST", "/api/signals", ("text",), ("text", "channel"),
                   "log_signal"),
    "set_watch": ("Set up the watch of an adopted project", "POST", "/api/projects/{pid}/watch", (),
                  ("parts", "subscription"), "watch_setup"),
    "check_destinations": ("Check the destinations now", "POST", "/api/projects/{pid}/destinations/check", (), (),
                           "destinations_check"),
    # Agent operations (FR-AOP1): an optimisation filed as a change, the Optimise audit recorded
    "file_agent_optimisation": ("File an optimisation as a change", "POST",
                                "/api/projects/{pid}/agent-ops/proposals/{proposal}/change", ("proposal",), (),
                                "agent_ops_change"),
    "record_agent_ops_audit": ("Record the Optimise audit", "POST", "/api/agent-ops/audit", (), ("project",),
                               "agent_ops_audit"),
    "set_model_price": ("Set a model's price", "POST", "/api/agent-ops/prices", ("model",),       # FR-AOP2
                        ("model", "input", "output", "cached", "local", "plan"), "agent_ops_price"),
    # integrations and data (kernel/itdata_actions.py, FR-ITD1): the project the body names, else the platform's
    "check_integrations": ("Check the integrations now", "POST", "/api/it-data/check", (), ("project", "item"),
                           "itdata_check"),
    "disable_connection": ("Turn a connection off", "POST", "/api/it-data/disable", ("item",),
                           ("project", "item", "reason"), "itdata_disable"),
    "remind_rotation": ("Remind to rotate a credential", "POST", "/api/it-data/rotate-reminder", ("credential",),
                        ("project", "credential", "days"), "itdata_rotate"),
    # epics (kernel/epics.py, FR-S2): made and linked by a business owner or product owner, as on the Board
    "create_epic": ("Create an epic", "POST", "/api/projects/{pid}/epics", ("title",),
                    ("title", "owner", "criterion", "requirements", "questions"), "epic_new"),
    "link_epic": ("Change what an epic holds", "POST", "/api/projects/{pid}/epics/{epic}", ("epic",),
                  ("requirements", "questions", "owner", "criterion"), "epic_link"),
}
from kernel.hitl_chat import OPS as _HITL_OPS  # noqa: E402  (people in the loop, FR-HITL1)

OPS.update(_HITL_OPS)
from kernel.itops_chat import OPS as _ITOPS_OPS  # noqa: E402  (what IT checks, eval sets, any assessment, FR-ITO1)

OPS.update(_ITOPS_OPS)
from kernel.alignment_triage_chat import OPS as _ALIGN_OPS  # noqa: E402  (the alignment's triage, FR-ORG1)

OPS.update(_ALIGN_OPS)
from kernel.observe_chat import OPS as _OBSERVE_OPS  # noqa: E402  (observer links, FR-SHR1)

OPS.update(_OBSERVE_OPS)
from kernel.native_chat import OPS as _NATIVE_OPS  # noqa: E402  (a project's own sources, FR-SRC1)

OPS.update(_NATIVE_OPS)
from kernel.start_here_chat import OPS as _TASK_OPS  # noqa: E402  (a task's start, done and hand-off, FR-LND1)

OPS.update(_TASK_OPS)
from kernel.ide_chat import OPS as _IDE_OPS  # noqa: E402  (connect a coding agent to Rihmasto, FR-IDE2)

OPS.update(_IDE_OPS)
from kernel.feedback_loop_chat import OPS as _LOOP_OPS  # noqa: E402  (the feedback loop you can see, FR-FBL1)

OPS.update(_LOOP_OPS)
from kernel.fixes_chat import OPS as _FIX_OPS  # noqa: E402  (fixes and batch apply, F2, FR-FIX1)

OPS.update(_FIX_OPS)
from kernel.health_chat import OPS as _HEALTH_OPS  # noqa: E402  (secret-scan hits judged on Health, FR-HLT1)

OPS.update(_HEALTH_OPS)
from kernel.swarm_chat import OPS as _SWARM_OPS  # noqa: E402  (nudge any coding agent, FR-SWM1)

OPS.update(_SWARM_OPS)
from kernel.ask_do_verbs import OPS as _VERB_OPS  # noqa: E402  (a part taken out, the kind of work, FR-ASK1)

OPS.update(_VERB_OPS)
from kernel.data_chat import OPS as _DATA_OPS  # noqa: E402  (Data and context: sync a project's code, FR-DAT1)

OPS.update(_DATA_OPS)
from kernel.insights_chat import OPS as _INSIGHTS_OPS  # noqa: E402  (Insights per persona: a play-test, FR-INS2)

OPS.update(_INSIGHTS_OPS)
from kernel.graph_chat import OPS as _GRAPH_OPS  # noqa: E402  (the knowledge graph's groups, changes, areas, FR-GRV2)

OPS.update(_GRAPH_OPS)
from kernel.status_chat import OPS as _STATUS_OPS  # noqa: E402  (scan, hand-offs, model presets, FR-STA1)

OPS.update(_STATUS_OPS)
from kernel.automation_chat import OPS as _AUTOMATION_OPS  # noqa: E402  (audit or apply on a project, FR-AUM1)

OPS.update(_AUTOMATION_OPS)
from kernel.signals_chat import OPS as _SIGNAL_OPS  # noqa: E402  (the Square: sources, themes, marks, FR-SIG1)

OPS.update(_SIGNAL_OPS)
from kernel.decide_chat import OPS as _DECIDE_OPS  # noqa: E402  (settle decisions, stop a batch, FR-DEC1)

OPS.update(_DECIDE_OPS)
from kernel.connect_chat import OPS as _CONNECT_OPS  # noqa: E402  (connected vs needed: test, disconnect, FR-CNX1)

OPS.update(_CONNECT_OPS)
from kernel.agent_rules_chat import OPS as _AGENT_RULES_OPS  # noqa: E402  (the agents' rules recorded, FR-AGR1)

OPS.update(_AGENT_RULES_OPS)
from kernel.govern_chat import OPS as _GOVERN_OPS  # noqa: E402  (audit or enforce, anchor, posture, levels, FR-GOV1)

OPS.update(_GOVERN_OPS)
# Operations that act on a project (their path names {pid}), and those an archived project still takes.
ON_ARCHIVED = ("restore_project", "remove_project")
_PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_:.-]{0,80}\Z")


def label(op: str) -> str:
    return OPS[op][0]


def control(op: str) -> str:
    return OPS[op][5]


def needs_project(op: str) -> bool:
    return "{pid}" in OPS[op][2]


def call(op: str, args: dict[str, Any], pid: str | None) -> dict[str, Any]:
    """The request Confirm sends: the table's method and path, filled with plain ids only, and its body."""
    _, method, path, needed, sent, _ = OPS[op]
    values = {"pid": pid or "", **{k: args.get(k) for k in needed}}
    for key in re.findall(r"\{(\w+)\}", path):
        if not _PLAIN.match(str(values.get(key) or "")):
            raise ValueError(f"{key} is not a plain id")
    filled = path.format(**{k: str(v) for k, v in values.items() if isinstance(v, (str, int))})
    return {"method": method, "path": filled, "body": {k: args[k] for k in sent if k in args}}


def _project_problem(factory: Any, op: str, pid: str | None) -> str | None:
    if not needs_project(op):
        return None
    if pid and pid.startswith("_"):      # Rihmasto itself: its proposals are decided; it has no checks of its own
        return "Rihmasto itself runs no pipeline and has no Health checks of its own: open a project, or name it"
    if not pid:
        return "no project is open: open the project first, or name it"
    path = factory.projects_dir / pid / "project.json"
    if not path.exists():
        return f"no project {pid}"
    from kernel.project_archive import is_archived

    archived = is_archived(factory.project(pid))
    if archived and op not in ON_ARCHIVED:
        return f"{pid} is archived: restore it first"
    if op in ON_ARCHIVED and not archived:
        return f"{pid} is not archived" + (": archive it first" if op == "remove_project" else "")
    return None


def _archive_problem(op: str, args: dict[str, Any], pid: str | None, persona: str) -> str | None:
    """Archiving, restoring and removing: who may, and a removal confirmed by the project's id."""
    if op not in ("archive_project", *ON_ARCHIVED):
        return None
    from kernel.project_archive import ARCHIVERS

    if persona not in ARCHIVERS:
        return f"as {persona} you may not archive, restore or remove a project (may: {', '.join(ARCHIVERS)})"
    if op == "remove_project" and str(args.get("confirm")) != pid:
        return "a removal is confirmed by naming the project's id"
    return None


def check(factory: Any, project: Any, persona: str, args: dict[str, Any]) -> str | None:
    """None when the ``act`` proposal may be offered; then ``args["call"]`` holds the request Confirm sends."""
    op = str(args.get("op") or "")
    if op not in OPS:
        return f"unknown operation {op!r}"
    pid = str(args.get("project") or (project.pid if project is not None else "")) or None
    missing = [k for k in OPS[op][3] if args.get(k) in (None, "", [])]
    if missing:
        return f"missing {', '.join(missing)}"
    from kernel.ask_gate import refused  # never offered to a persona its route refuses (FR-ASK1)

    why = _project_problem(factory, op, pid) or _archive_problem(op, args, pid, persona) or refused(op, args, persona)
    if why:
        return why
    try:
        args["call"] = call(op, args, pid)
    except (ValueError, KeyError, IndexError) as exc:
        return str(exc)
    args.setdefault("summary", label(op) + (f" ({pid})" if pid and needs_project(op) else ""))
    args["control"] = control(op)
    return None


def proposal(factory: Any, op: str, args: dict[str, Any], *, persona: str, project: Any = None,
             summary: str | None = None) -> dict[str, Any] | None:
    """An ``act`` proposal, checked; None when it may not be offered."""
    full = {"op": op, **args, **({"summary": summary} if summary else {})}
    if check(factory, project, persona, full):
        return None
    if platform_wide(op, full):     # kept for every project: the proposal says Rihmasto, not the open project
        return {"action": "act", "args": full, "persona": persona, "project": None, "scope": "platform"}
    pid = full.get("project") or (project.pid if project is not None else None)
    return {"action": "act", "args": full, "persona": persona, "project": pid, "scope": "project"}


PLATFORM_OPS = ("set_model_price", "use_local_model")   # Models setup is machine-wide (SW-ask-do-2)


def platform_wide(op: str, args: dict[str, Any]) -> bool:
    """Whether the operation changes Rihmasto for every project (FR-AOP3): a model's price, or an operation whose
    body may name a project and names none (the platform's audit, the platform's integrations)."""
    if needs_project(op):
        return False
    return op in PLATFORM_OPS or ("project" in OPS[op][4] and not args.get("project"))
