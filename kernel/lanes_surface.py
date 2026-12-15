"""Gnomon 0.6.12 lane surface compilation: ``[context]`` and ``[roles.<name>.escalate]``."""

from __future__ import annotations

import json
from typing import Any

from kernel.harness_model import is_harness

CONTEXT_KEYS = ("compact_on_kv_pct", "leg_ledger", "max_tool_output_bytes")
ESCALATE_KEYS = ("model", "endpoint", "on", "max_steps_after", "carry")


def _pos_int(value: Any, name: str, *, upper: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or (upper is not None and value > upper):
        bound = f"between 1 and {upper}" if upper is not None else "a positive integer"
        raise ValueError(f"{name} must be {bound}, got {value!r}")
    return value


def _str_val(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value


def compile_context(routing: dict[str, Any]) -> list[str]:
    """Compile optional routing ``context`` settings into Gnomon ``[context]`` TOML lines."""
    ctx = routing.get("context")
    if ctx is None or ctx == {}:
        return []
    if not isinstance(ctx, dict):
        raise ValueError("routing context must be an object")
    unknown = sorted(set(ctx) - set(CONTEXT_KEYS))
    if unknown:
        raise ValueError(f"unknown context key(s): {', '.join(unknown)}")
    lines: list[str] = []
    if "compact_on_kv_pct" in ctx and ctx["compact_on_kv_pct"] is not None:
        lines.append(f"compact_on_kv_pct = {_pos_int(ctx['compact_on_kv_pct'], 'compact_on_kv_pct', upper=100)}")
    if "leg_ledger" in ctx and ctx["leg_ledger"] is not None:
        val = ctx["leg_ledger"]
        if not isinstance(val, bool):
            raise ValueError(f"leg_ledger must be a boolean, got {val!r}")
        lines.append(f"leg_ledger = {'true' if val else 'false'}")
    if "max_tool_output_bytes" in ctx and ctx["max_tool_output_bytes"] is not None:
        lines.append(f"max_tool_output_bytes = {_pos_int(ctx['max_tool_output_bytes'], 'max_tool_output_bytes')}")
    return ["[context]", *lines, ""] if lines else []


def _escalate_extras(esc: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if "on" in esc and esc["on"] is not None:
        items = esc["on"]
        if not isinstance(items, list) or not items or not all(isinstance(x, str) and x.strip() for x in items):
            raise ValueError(f"escalate.on must be a non-empty list of strings, got {items!r}")
        lines.append("on = [" + ", ".join(json.dumps(x) for x in items) + "]")
    if "max_steps_after" in esc and esc["max_steps_after"] is not None:
        lines.append(f"max_steps_after = {_pos_int(esc['max_steps_after'], 'escalate.max_steps_after')}")
    if "carry" in esc and esc["carry"] is not None:
        lines.append(f"carry = {json.dumps(_str_val(esc['carry'], 'escalate.carry'))}")
    return lines


def compile_escalate(role_name: str, spec: dict[str, Any]) -> list[str]:
    """Compile optional ``roles.<name>.escalate`` into ``[roles.<name>.escalate]`` TOML lines."""
    esc = spec.get("escalate")
    if esc is None:
        return []
    if not isinstance(esc, dict):
        raise ValueError(f"{role_name}.escalate must be an object")
    unknown = sorted(set(esc) - set(ESCALATE_KEYS))
    if unknown:
        raise ValueError(f"{role_name}.escalate has unknown key(s): {', '.join(unknown)}")
    model = _str_val(esc.get("model"), f"{role_name}.escalate.model")
    endpoint = _str_val(esc.get("endpoint"), f"{role_name}.escalate.endpoint")
    return [f"[roles.{role_name}.escalate]", f"model = {json.dumps(model)}", f"endpoint = {json.dumps(endpoint)}",
            *_escalate_extras(esc), ""]


def role_endpoints(routing: dict[str, Any], roles_used: list[str] | tuple[str, ...]) -> list[str]:
    """Collect and validate all endpoints referenced by ``roles_used`` (primary, fallback, escalate)."""
    roles = routing.get("roles") or {}
    known = routing.get("endpoints") or {}
    names: set[str] = set()
    for role in roles_used:
        spec = roles.get(role) or {}
        for sub in (spec, spec.get("fallback"), spec.get("escalate")):
            if isinstance(sub, dict) and sub.get("endpoint"):
                ep = str(sub["endpoint"])
                if ep not in known:
                    raise ValueError(f"role {role!r} names unknown endpoint {ep!r}")
                names.add(ep)
    return sorted(names)


def _model_family(routing: dict[str, Any], model: str) -> str:
    return str((routing.get("models") or {}).get(model, {}).get("family") or model.split("-")[0])


def check_escalation_routing(routing: dict[str, Any], verifier_family: str) -> None:
    """Validate escalate blocks and enforce the cross-family verifier invariant on builder.escalate."""
    roles = routing.get("roles") or {}
    endpoints = routing.get("endpoints") or {}
    for role, spec in roles.items():
        if not isinstance(spec, dict) or spec.get("escalate") is None:
            continue
        compile_escalate(role, spec)
        ep = spec["escalate"]["endpoint"]
        if ep not in endpoints:
            raise ValueError(f"the {role}'s escalate names unknown endpoint {ep!r}")
        if is_harness(endpoints[ep]):
            raise ValueError(f"the {role}'s escalate is a harness: a harness cannot be an escalate target")
    if roles.get("verifier", {}).get("escalate"):
        raise ValueError("the verifier has no escalate route: a judge from the builder's family is no judge")
    esc = roles.get("builder", {}).get("escalate")
    if isinstance(esc, dict) and esc.get("model"):
        fam = _model_family(routing, str(esc["model"]))
        if fam == verifier_family:
            raise ValueError("the builder's escalate model must also be a different model family from the verifier "
                             f"(both are {fam})")
