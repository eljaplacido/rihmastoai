"""Following the cloud agents in the automations (FR-CLD2 with FR-AUT1), plugged in with two calls:

    kernel/automations_text.py     register(au.ACTIONS, TEMPLATES)      the action and the templates
    kernel/automations_actions.py  register_handler(HANDLERS)           how the action runs

- the action **cloud_follow** reads and records what the project's cloud and remote agents did
  (kernel/cloud_follow.py), signed by the automation's owner; its records name the automation, with the owner as
  operator;
- the template **follow every 15 minutes** runs it on a project; **notify when an agent's pull request changes**
  tells a channel when a follow recorded a changed state. A GitHub webhook relayed through kernel/hooks.py may be the
  trigger instead of the schedule (a ``hook`` trigger on the same action).

None decides anything: a follow records what agents did, and a notice tells people.
"""

from __future__ import annotations

from typing import Any

ACTION = "cloud_follow"
PERSONAS = ("developer", "it", "operations", "ai_architect", "product_owner")
TEMPLATES: list[dict[str, Any]] = [
    {"id": "cloud_follow_15m", "label": "Follow the cloud agents every 15 minutes", "needs": ["project"],
     "about": "Every 15 minutes, read what cloud and remote agents (Copilot, Codex, Claude Code on the web, bots) did "
              "on a project: their pull requests, CI and pushed branches are recorded and posted in the agent channel.",
     "draft": {"name": "Cloud agents, every 15 minutes", "trigger": {"kind": "schedule", "every": "15m"},
               "action": {"kind": ACTION}, "scope": {"kind": "project", "projects": []}}},
    {"id": "cloud_ci_failed_notify", "label": "Notify when an agent's pull request changes", "needs": ["subscription"],
     "about": "When a follow records that a cloud agent's pull request changed state (CI failed, approved, merged), "
              "notify a channel.",
     "draft": {"name": "An agent's pull request changed",
               "trigger": {"kind": "event", "types": ["cloud_output_changed"]},
               "action": {"kind": "notify", "subscription": "",
                          "text": "{project}: an agent's pull request changed state ({event})"},
               "scope": {"kind": "factory"}}},
]


def register(actions: dict[str, dict[str, Any]], templates: list[dict[str, Any]]) -> None:
    """Add the action to the allow-list and the templates to the builder's starting points (idempotent)."""
    actions.setdefault(ACTION, {"label": "read what the cloud and remote agents did", "personas": PERSONAS,
                                "per_project": True})
    known = {t["id"] for t in templates}
    templates.extend(t for t in TEMPLATES if t["id"] not in known)


def run(factory: Any, a: dict[str, Any], f: dict[str, Any], tools: Any) -> dict[str, Any]:
    """The action: follow the firing's project, signed by the automation's owner."""
    from kernel import cloud_follow

    if not f.get("project"):
        raise ValueError("cloud_follow acts on a project, and the firing names none")
    owner = a["owner"]
    got = cloud_follow.follow(factory.project(f["project"]), person=owner["person"], persona=owner["persona"],
                              via=f"automation {a['id']}")
    if not any(got["measured"].values()):
        return {"outcome": "nothing", "detail": f"not measured: {got['said']}"[:300]}
    return {"outcome": "done" if got["seen"] or got["changed"] else "nothing",
            "detail": f"{len(got['seen'])} new outputs, {len(got['changed'])} changed"
                      + (f", {len(got['answered'])} asks answered" if got["answered"] else "")}


def register_handler(handlers: dict[str, Any]) -> None:
    """How the action runs."""
    handlers.setdefault(ACTION, run)


__all__ = ["ACTION", "TEMPLATES", "register", "register_handler", "run"]
