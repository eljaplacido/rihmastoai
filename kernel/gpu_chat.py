"""Ask Rihma: "do I need a GPU?" (FR-SET1), answered from the routing the factory runs on, by rule, no model.

Rihmasto needs no GPU: every role routes to a hosted model or a coding agent, and a local model server (a GPU on
this machine or on your network) is only an option. The answer reads the real state:

- the merged routing (kernel/routing.json with this machine's kernel/routing.local.json over it, kernel/lanes.py):
  for each role whether its primary and its fallback endpoint are local (this machine or a private network,
  kernel/confidential.py) or hosted (a hosted model, or a coding agent's model);
- each role's last Test (kernel/model_status.py);
- whether each hosted endpoint's key variable is set (its name only, never its value).

Next steps by state: a role with only a local path, use a preset for all roles or a coding agent as the model; a
hosted path whose key is not set, Models setup; otherwise nothing to do. A question naming a registered machine with
a verb such as test or connect stays the machines answer's (kernel/connect_chat.py).
"""

from __future__ import annotations

import os
import re
from typing import Any

ASKS = re.compile(r"\b(?:(?:do|does|will|would)\s+(?:i|we|it|rihmasto)\s+(?:need|require)|need(?:s|ed)?|"
                  r"require[sd]?|required|without|run\b[^?]*\bwithout|no)\b[^?]{0,40}"
                  r"\b(?:gpus?|graphics cards?|graphics processors?)\b"
                  r"|\b(?:gpus?|graphics cards?)\b[^?]{0,30}\b(?:needed|required|necessary|a must)\b"
                  r"|\btarvitse\w*\s+\w*\s*(?:gpu\w*|näytönohja\w*)", re.IGNORECASE)
MACHINE_VERB = re.compile(r"\b(?:test|connect|add|register|reach|ssh|ping)\b", re.IGNORECASE)


def asks(question: str) -> bool:
    """Whether the question asks if a GPU is needed."""
    return bool(question) and ASKS.search(question) is not None


def _names_machine(factory: Any, question: str) -> bool:
    from kernel import machines

    low = (question or "").lower()
    try:
        listed = machines.listed(factory)
    except (OSError, ValueError, KeyError):
        return False
    return bool(MACHINE_VERB.search(low)) and any(str(m.get("name") or "").lower() in low for m in listed)


def _where(routing: dict[str, Any], name: str | None) -> dict[str, Any] | None:
    """One endpoint by name: local or hosted, and its key variable's name and whether it is set."""
    from kernel.confidential import is_local

    if not name:
        return None
    ep = (routing.get("endpoints") or {}).get(name) or {}
    local = is_local(ep.get("url"), ep)
    key = ep.get("api_key_env")
    return {"endpoint": name, "local": local, "key": key, "key_set": bool(key and os.environ.get(key))}


def paths(routing: dict[str, Any]) -> list[dict[str, Any]]:
    """Each role's primary and fallback endpoint, local or hosted, and whether it has a hosted path."""
    out = []
    for role, spec in sorted((routing.get("roles") or {}).items()):
        primary = _where(routing, spec.get("endpoint"))
        fallback = _where(routing, (spec.get("fallback") or {}).get("endpoint"))
        hosted = [p for p in (primary, fallback) if p and not p["local"]]
        out.append({"role": role, "primary": primary, "fallback": fallback, "hosted": bool(hosted),
                    "key_missing": [p["key"] for p in hosted if p["key"] and not p["key_set"]]})
    return out


def state(factory: Any) -> dict[str, Any]:
    """The routing's roles, which have only a local path, which miss a hosted key, and each role's last Test."""
    from kernel import lanes, model_status

    try:
        routing = lanes.load_routing()
    except (OSError, ValueError) as exc:
        return {"roles": [], "error": str(exc), "local_only": [], "keys_missing": []}
    roles = paths(routing)
    tests = model_status.kept(factory)
    for r in roles:
        r["last_test"] = (tests.get(r["role"]) or {}).get("ok")
    return {"roles": roles, "local_only": [r["role"] for r in roles if not r["hosted"]],
            "keys_missing": sorted({k for r in roles for k in r["key_missing"]})}


def _out(text: str, control: str | None, actions: list[dict[str, Any]]) -> dict[str, Any]:
    propose = [{"action": "open", "args": {"route": "#/models", "control": a["control"]}, "why": a["label"],
                "project": None} for a in actions]
    return {"answer": text, "navigate": {"route": "#/models", **({"control": control} if control else {})},
            "propose": propose, "dropped": [], "sources": [], "by": "rule", "matches": ["models"]}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer to "do I need a GPU?", from the routing; None for any other question."""
    if not asks(question) or _names_machine(factory, question):
        return None
    got = state(factory)
    lead = ("No. Every role routes to a hosted model or your coding agent; a local GPU only adds local models as an "
            "option.")
    if got.get("error"):
        return _out(f"{lead} The routing could not be read here ({got['error']}): open Models setup.", "models", [])
    roles = ", ".join(f"{r['role']} ({'hosted' if r['hosted'] else 'local only'})" for r in got["roles"])
    if got["local_only"]:
        who = ", ".join(got["local_only"])
        return _out(f"Not by design, but on this machine {who} route only to a local model server, so they need one "
                    f"running. Roles: {roles}. Next: Use a preset for all roles (a hosted one), or Use Claude Code as "
                    "the model, on Models setup.", "models_preset_all",
                    [{"control": "models_preset_all", "label": "Use a preset for all roles"},
                     {"control": "models_use_claude", "label": "Use Claude Code as the model"}])
    if got["keys_missing"]:
        keys = ", ".join(got["keys_missing"])
        return _out(f"{lead} Roles: {roles}. The hosted path needs its key variable set here ({keys}, the names "
                    "only): set it, then Test each role on Models setup.", "models",
                    [{"control": "models", "label": "Open Models setup"}])
    return _out(f"{lead} Roles: {roles}. Nothing to do.", None, [])


__all__ = ["answer", "asks", "paths", "state"]
