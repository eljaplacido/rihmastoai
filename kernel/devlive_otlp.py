"""OpenTelemetry logs (OTLP/HTTP JSON) from a coding agent's own exporter, read as dev-event/1 (FR-DEV4).

A coding agent that exports its events as OpenTelemetry logs (``OTEL_LOGS_EXPORTER=otlp``,
``OTEL_EXPORTER_OTLP_PROTOCOL=http/json``) posts an ``ExportLogsServiceRequest`` to ``/i/v1/logs``. Each log
record's ``event.name`` attribute (or its body, when that is the name) is mapped through ``OTLP_EVENTS``; a name not
in the table becomes ``other`` with its name only. The session is the record's ``session.id`` (or
``conversation.id``) attribute, else the resource's; the harness is the resource's ``service.name``; the project
hint is the resource's ``rihmasto.project``. OTLP records carry no working folder, so they are attributed by the
token's one project or that hint. A record's body is never kept beyond 140 redacted characters.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from kernel import devlive_contract as contract

# event name -> dev-event/1 event ("tool.result": tool.completed, or tool.failed when success is false)
OTLP_EVENTS = {
    "claude_code.user_prompt": "prompt.submitted", "claude_code.tool_result": "tool.result",
    "claude_code.api_error": "other", "claude_code.api_request": "other", "claude_code.tool_decision": "other",
    "codex.conversation_starts": "session.started", "codex.user_prompt": "prompt.submitted",
    "codex.tool_result": "tool.result", "codex.tool_decision": "other", "codex.api_request": "other",
    "codex.sse_event": "other",
}
SERVICES = {"claude-code": "claude-code", "claude_code": "claude-code", "codex": "codex", "codex_cli_rs": "codex",
            "codex-cli": "codex"}
SESSION_KEYS = ("session.id", "conversation.id", "thread.id")


def _value(v: Any) -> Any:
    if not isinstance(v, dict):
        return None
    for key in ("stringValue", "boolValue", "intValue", "doubleValue"):
        if key in v:
            return v[key]
    return None


def attributes(items: Any) -> dict[str, Any]:
    """OTLP's ``[{key, value: {stringValue: ...}}]`` as a plain dict."""
    return {str(a.get("key")): _value(a.get("value")) for a in items or [] if isinstance(a, dict) and a.get("key")}


def _harness(service: Any) -> str:
    name = str(service or "other").strip().lower()
    return SERVICES.get(name) or (re.sub(r"[^a-z0-9._-]", "-", name)[:40] or "other")


def _at(rec: dict[str, Any], now: float) -> str:
    import datetime as dt

    nanos = rec.get("timeUnixNano") or rec.get("observedTimeUnixNano")
    try:
        when = int(str(nanos)) / 1e9
    except (TypeError, ValueError):
        when = now
    return contract.stamp(dt.datetime.fromtimestamp(when, dt.UTC))


def _kind(name: str, attrs: dict[str, Any]) -> str:
    kind = OTLP_EVENTS.get(name, "other")
    if kind == "tool.result":
        kind = "tool.failed" if str(attrs.get("success")).lower() == "false" else "tool.completed"
    return kind


def _what(name: str, kind: str, attrs: dict[str, Any], body: Any) -> dict[str, Any]:
    what: dict[str, Any] = {"name": name}
    if kind == "prompt.submitted":
        what["summary"] = attrs.get("prompt") or (body if body not in OTLP_EVENTS else None)
    if attrs.get("tool_name"):
        what["tool"] = str(attrs["tool_name"])
    return what


def _event(rec: dict[str, Any], res: dict[str, Any], now: float, n: int) -> dict[str, Any]:
    attrs = attributes(rec.get("attributes"))
    body = _value(rec.get("body"))
    name = str(attrs.get("event.name") or (body if body in OTLP_EVENTS else "") or "unknown")
    kind = _kind(name, attrs)
    session = next((str(attrs.get(k) or res.get(k)) for k in SESSION_KEYS if attrs.get(k) or res.get(k)), None)
    at = _at(rec, now)
    eid = hashlib.sha256(f"{session}|{name}|{at}|{rec.get('timeUnixNano')}|{n}".encode()).hexdigest()[:24]
    out: dict[str, Any] = {"v": 1, "id": eid, "at": at, "event": kind, "where": {},
                           "agent": {"harness": _harness(res.get("service.name"))},
                           "what": _what(name, kind, attrs, body)}
    if session:
        out["agent"]["session"] = session[:80]
    if res.get("rihmasto.project"):
        out["where"]["project"] = str(res["rihmasto.project"])
    return out


def events(doc: Any, *, now: float) -> tuple[list[dict[str, Any]], int, str]:
    """The wire events of one OTLP logs request, how many records were rejected, and why (the first reason)."""
    if not isinstance(doc, dict) or not isinstance(doc.get("resourceLogs"), list):
        raise ValueError("send an OTLP/HTTP JSON ExportLogsServiceRequest (resourceLogs)")
    out: list[dict[str, Any]] = []
    rejected, why, n = 0, "", 0
    for rl in doc["resourceLogs"]:
        res = attributes(((rl or {}).get("resource") or {}).get("attributes"))
        for sl in (rl or {}).get("scopeLogs") or []:
            for rec in (sl or {}).get("logRecords") or []:
                n += 1
                if not isinstance(rec, dict):
                    rejected, why = rejected + 1, why or "a log record is an object"
                    continue
                out.append(_event(rec, res, now, n))
    if len(out) > contract.MAX_EVENTS_PER_POST:
        raise contract.TooMany(f"at most {contract.MAX_EVENTS_PER_POST} log records in one post")
    return out, rejected, why


__all__ = ["OTLP_EVENTS", "attributes", "events"]
