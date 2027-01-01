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
    "gnomon.run": "session.started", "gnomon.tool_call": "tool.completed", "gnomon.tool_result": "tool.result",
    "gnomon.guard_decision": "other", "gnomon.model_call": "other", "gnomon.verify": "other",
}
SERVICES = {"claude-code": "claude-code", "claude_code": "claude-code", "codex": "codex", "codex_cli_rs": "codex",
            "codex-cli": "codex", "gnomon": "gnomon"}
SESSION_KEYS = ("session.id", "conversation.id", "thread.id", "gnomon.session_sha256")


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


def _span_at(nanos: Any, now: float) -> str:
    return _at({"timeUnixNano": nanos}, now)


def _span_session(attrs: dict[str, Any], res: dict[str, Any], span: dict[str, Any]) -> str | None:
    found = next((str(attrs.get(k) or res.get(k)) for k in SESSION_KEYS if attrs.get(k) or res.get(k)), None)
    if found:
        return found
    trace_id = span.get("traceId")
    return str(trace_id) if isinstance(trace_id, str) and trace_id else None


def _span_row(name: str, attrs: dict[str, Any], res: dict[str, Any], session: str | None,
              nanos: Any, now: float, n: int) -> dict[str, Any]:
    kind = _kind(name, attrs)
    at = _span_at(nanos, now)
    eid = hashlib.sha256(f"span|{session}|{name}|{at}|{nanos}|{n}".encode()).hexdigest()[:24]
    out: dict[str, Any] = {"v": 1, "id": eid, "at": at, "event": kind, "where": {},
                           "agent": {"harness": _harness(res.get("service.name"))},
                           "what": {"name": name}}
    if attrs.get("tool_name"):
        out["what"]["tool"] = str(attrs["tool_name"])
    if session:
        out["agent"]["session"] = session[:80]
    if res.get("rihmasto.project"):
        out["where"]["project"] = str(res["rihmasto.project"])
    return out


def _emit_span_and_events(
    span: Any, res: dict[str, Any], now: float, n: int,
) -> tuple[list[dict[str, Any]], int, str, int]:
    n += 1
    if not isinstance(span, dict):
        return [], 1, "a span is an object", n
    sattrs = attributes(span.get("attributes"))
    session = _span_session(sattrs, res, span)
    sname = str(span.get("name") or "unknown")
    st = span.get("endTimeUnixNano") or span.get("startTimeUnixNano")
    rows = [_span_row(sname, sattrs, res, session, st, now, n)]
    rejected, why = 0, ""
    for ev in span.get("events") or []:
        n += 1
        if not isinstance(ev, dict):
            rejected, why = rejected + 1, why or "a span event is an object"
            continue
        eattrs = attributes(ev.get("attributes"))
        ename = str(ev.get("name") or eattrs.get("event.name") or "unknown")
        rows.append(_span_row(ename, eattrs, res, session, ev.get("timeUnixNano") or st, now, n))
    return rows, rejected, why, n


def _span_events(doc: dict[str, Any], *, now: float) -> tuple[list[dict[str, Any]], int, str]:
    out: list[dict[str, Any]] = []
    rejected, why, n = 0, "", 0
    for rs in doc.get("resourceSpans") or []:
        res = attributes(((rs or {}).get("resource") or {}).get("attributes"))
        for ss in (rs or {}).get("scopeSpans") or []:
            for span in (ss or {}).get("spans") or []:
                rows, srej, swhy, n = _emit_span_and_events(span, res, now, n)
                out.extend(rows)
                rejected += srej
                why = why or swhy
    if len(out) > contract.MAX_EVENTS_PER_POST:
        raise contract.TooMany(f"at most {contract.MAX_EVENTS_PER_POST} span records in one post")
    return out, rejected, why


def _log_events(doc: dict[str, Any], *, now: float) -> tuple[list[dict[str, Any]], int, str]:
    out: list[dict[str, Any]] = []
    rejected, why, n = 0, "", 0
    for rl in doc.get("resourceLogs") or []:
        res = attributes(((rl or {}).get("resource") or {}).get("attributes"))
        for sl in (rl or {}).get("scopeLogs") or []:
            for rec in (sl or {}).get("logRecords") or []:
                n += 1
                if not isinstance(rec, dict):
                    rejected, why = rejected + 1, why or "a log record is an object"
                    continue
                out.append(_event(rec, res, now, n))
    return out, rejected, why


def events(doc: Any, *, now: float) -> tuple[list[dict[str, Any]], int, str]:
    """The wire events of one OTLP logs or spans request, how many records were rejected, and why."""
    msg = "send an OTLP/HTTP JSON ExportLogsServiceRequest (resourceLogs) or ExportTraceServiceRequest (resourceSpans)"
    if not isinstance(doc, dict):
        raise ValueError(msg)
    has_logs = isinstance(doc.get("resourceLogs"), list)
    has_spans = isinstance(doc.get("resourceSpans"), list)
    if not has_logs and not has_spans:
        raise ValueError(msg)
    lout, lrej, lwhy = _log_events(doc, now=now) if has_logs else ([], 0, "")
    sout, srej, swhy = _span_events(doc, now=now) if has_spans else ([], 0, "")
    out = lout + sout
    if len(out) > contract.MAX_EVENTS_PER_POST:
        raise contract.TooMany(f"at most {contract.MAX_EVENTS_PER_POST} log records in one post")
    return out, lrej + srej, lwhy or swhy


__all__ = ["OTLP_EVENTS", "attributes", "events"]
