"""dev-event/1: the one open contract any agent or tool reports development events in (FR-DEV4).

One JSON object per event, sent as a JSON array or as JSON lines (``application/x-ndjson``)::

    {"v": 1, "id": "c0de-42", "at": "2026-12-02T10:41:07Z", "event": "test.ran",
     "agent": {"harness": "claude-code", "session": "1a2b3c4d"},
     "where": {"cwd": "/home/me/src/shop", "project": "shop"},
     "what": {"summary": "run the cart tests", "tool": "Bash", "files": ["src/cart.py"],
              "test": {"command": "pytest -q", "outcome": "failed", "passed": 41, "failed": 2}}}

``checked`` holds each field to its rule and refuses a line with its reason (``Refused``), never silently: the
version, the id, a time with its zone (at most five minutes ahead, at most ``KEEP_DAYS`` old), a known event, the
harness and session words, an absolute working folder without control characters. Text is redacted again here
(kernel/local_agents.py's secret patterns, 140 characters), files are made relative to the folder or reduced to
their names, a git remote loses any ``user:pass@``, and any other field is dropped and counted. Who sent it and from
which machine are never read from the payload: ``normalise`` takes them from the token, the machine read or the
server's operator.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any

from kernel.devsessions import BRANCH
from kernel.local_agents import _clean_text

EVENTS = ("session.started", "session.ended", "session.waiting", "prompt.submitted", "tool.completed",
          "tool.failed", "file.changed", "test.ran", "git.state", "ide.active", "other")
SESSIONLESS = ("git.state", "ide.active")
SOURCES = ("ssh", "relay", "otlp", "mcp", "import", "here")
KEEP_DAYS = 7
SKEW_S = 300
MAX_EVENTS_PER_POST = 500
MAX_COUNT = 10 ** 6
ID = re.compile(r"[A-Za-z0-9._:-]{1,80}\Z")
HARNESS = re.compile(r"[a-z0-9._-]{1,40}\Z")
PROJECT = re.compile(r"[a-z0-9][a-z0-9-]{0,80}\Z")
APP = re.compile(r"[a-z0-9._-]{1,30}\Z")
ABSOLUTE = re.compile(r"(?:/|~/|[A-Za-z]:[\\/])")
OUTCOMES = ("passed", "failed", "unknown")
REPORTERS = ("step", "probe")     # agent.reporter: each step as it happens, or the probe's summary per session (OBS2)
TOP = ("v", "id", "at", "event", "agent", "where", "what")
WHAT = ("summary", "tool", "target", "files", "test", "git", "ide", "count", "runner", "name")
GIT_COUNTS = ("modified", "added", "deleted", "renamed", "conflicted", "untracked", "total")
CREDENTIALS = re.compile(r"(?<=//)[^/@\s]+@")


class Refused(ValueError):
    """One line the contract does not take, with its reason."""


class TooMany(ValueError):
    """A post holding more events than ``MAX_EVENTS_PER_POST``."""


def _when(text: Any) -> dt.datetime | None:
    if not isinstance(text, str) or not re.search(r"(?:Z|[+-]\d\d:?\d\d)\Z", text):
        return None
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def stamp(t: dt.datetime) -> str:
    """ISO-8601 in UTC to the second, with Z (2026-12-02T10:41:07Z)."""
    return t.astimezone(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _at(raw: Any, now: float) -> str:
    t = _when(raw)
    if t is None:
        raise Refused("at is an ISO-8601 time with its zone (2026-12-02T10:41:07Z)")
    age = now - t.timestamp()
    if age < -SKEW_S:
        raise Refused("at is more than five minutes in the future: check the clock there")
    if age > KEEP_DAYS * 86400:
        raise Refused(f"at is older than {KEEP_DAYS} days: Rihmasto keeps a week of development events")
    return stamp(t)


def _plain(value: Any, limit: int, what: str) -> str:
    text = str(value)
    if len(text) > limit or any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise Refused(f"{what} is at most {limit} characters with no control characters")
    return text


def folder(value: Any) -> str | None:
    """An absolute working folder (posix, ``~/``, or a Windows drive), at most 400 characters; else Refused."""
    if value in (None, ""):
        return None
    text = _plain(value, 400, "where.cwd")
    if not ABSOLUTE.match(text):
        raise Refused("where.cwd is an absolute folder (/home/me/src/shop, C:/work/shop)")
    return text.replace("\\", "/").rstrip("/") or "/"


def _files(value: Any, cwd: str | None) -> list[str]:
    if not isinstance(value, list):
        return []
    base = (cwd or "").lower().rstrip("/")
    out: list[str] = []
    for raw in value[:20]:
        path = _plain(raw, 200, "a file").replace("\\", "/")
        if ABSOLUTE.match(path):
            path = path[len(base) + 1:] if base and path.lower().startswith(base + "/") else path.rsplit("/", 1)[-1]
        if path and path not in out:
            out.append(path)
    return out


def _count(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COUNT:
        raise Refused(f"{what} is a whole number from 0 to {MAX_COUNT}")
    return value


def _test(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    outcome = value.get("outcome") or "unknown"
    if outcome not in OUTCOMES:
        raise Refused("what.test.outcome is passed, failed or unknown")
    out: dict[str, Any] = {"outcome": outcome, "command": _clean_text(value.get("command"), 120)}
    for key in ("passed", "failed"):
        if value.get(key) is not None:
            out[key] = _count(value[key], f"what.test.{key}")
    return out


def _branch(value: Any, what: str) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not BRANCH.match(value):
        raise Refused(f"{what} is a branch name of at most 120 characters")
    return value


def _branches(value: Any) -> list[dict[str, Any]]:
    out = []
    for b in value[:10] if isinstance(value, list) else []:
        if isinstance(b, dict) and _branch(b.get("name"), "a branch's name"):
            when = _when(b.get("last_commit_at"))
            out.append({"name": b["name"], "last_commit_at": stamp(when) if when else None,
                        "ahead": _count(b.get("ahead") or 0, "ahead"), "behind": _count(b.get("behind") or 0,
                                                                                         "behind")})
    return out


def _git(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    changed = value["changed"] if isinstance(value.get("changed"), dict) else {}
    out = {"branch": _branch(value.get("branch"), "what.git.branch"),
           "tracking": _branch(value.get("tracking"), "what.git.tracking"),
           "ahead": _count(value.get("ahead") or 0, "what.git.ahead"),
           "behind": _count(value.get("behind") or 0, "what.git.behind"),
           "changed": {k: _count(changed.get(k) or 0, f"what.git.changed.{k}") for k in GIT_COUNTS},
           "remote": CREDENTIALS.sub("", _plain(value.get("remote") or "", 200, "what.git.remote")) or None,
           "branches": _branches(value.get("branches"))}
    for key in ("oldest_change_at", "last_commit_at"):
        when = _when(value.get(key))
        out[key] = stamp(when) if when else None
    return out


def _ide(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    app = str(value.get("app") or "")
    if not APP.match(app):
        raise Refused("what.ide.app is a short lower-case name (vscode, jetbrains)")
    return {"app": app, "folder": folder(value.get("folder"))}


def _head(raw: dict[str, Any], now: float) -> dict[str, Any]:
    if raw.get("v") != 1:
        raise Refused(f"version {raw.get('v')!r} is not known; this cockpit reads dev-event/1")
    if not isinstance(raw.get("id"), str) or not ID.match(raw["id"]):
        raise Refused("id is 1 to 80 letters, digits or . _ : -")
    if raw.get("event") not in EVENTS:
        raise Refused(f"event {str(raw.get('event'))[:40]!r} is not one of {', '.join(EVENTS)}")
    agent = raw["agent"] if isinstance(raw.get("agent"), dict) else {}
    harness = str(agent.get("harness") or "")
    if not HARNESS.match(harness):
        raise Refused("agent.harness is a short lower-case name (claude-code, codex, opencode)")
    session = agent.get("session")
    if session is None and raw["event"] not in SESSIONLESS:
        raise Refused("agent.session is needed for this event")
    if session is not None and (not isinstance(session, str) or not ID.match(session)):
        raise Refused("agent.session is 1 to 80 letters, digits or . _ : -")
    reporter = agent.get("reporter") if agent.get("reporter") in REPORTERS else "step"
    return {"id": raw["id"], "at": _at(raw.get("at"), now), "event": raw["event"], "harness": harness,
            "session": session, "reporter": reporter}


def _dropped(raw: dict[str, Any]) -> int:
    what = raw["what"] if isinstance(raw.get("what"), dict) else {}
    agent = raw["agent"] if isinstance(raw.get("agent"), dict) else {}
    where = raw["where"] if isinstance(raw.get("where"), dict) else {}
    return (sum(1 for k in raw if k not in TOP) + sum(1 for k in what if k not in WHAT)
            + sum(1 for k in agent if k not in ("harness", "session", "version", "reporter"))
            + sum(1 for k in where if k not in ("cwd", "project")))


def checked(raw: Any, *, now: float, words: str = "summary") -> dict[str, Any]:
    """The normalised record without machine, person and source; Refused with the reason."""
    if not isinstance(raw, dict):
        raise Refused("each event is a JSON object")
    rec = _head(raw, now)
    where = raw["where"] if isinstance(raw.get("where"), dict) else {}
    what = raw["what"] if isinstance(raw.get("what"), dict) else {}
    hint = where.get("project")
    if hint is not None and (not isinstance(hint, str) or not PROJECT.match(hint)):
        raise Refused("where.project is a project id (shop, orders-1a2b)")
    cwd = folder(where.get("cwd"))
    test = _test(what.get("test"))
    rec.update(cwd=cwd, hint=hint, summary=None if words == "none" else _clean_text(what.get("summary"), 140),
               tool=_clean_text(what.get("tool"), 40), target=_clean_text(what.get("target"), 120 if test else 60),
               files=_files(what.get("files"), cwd), test=test, git=_git(what.get("git")), ide=_ide(what.get("ide")),
               count=_count(what["count"], "what.count") if what.get("count") is not None else None,
               name=_clean_text(what.get("name") or what.get("runner"), 80), dropped=_dropped(raw))
    return rec


def normalise(raw: Any, *, machine: str, person: str | None, source: str, now: float,
              words: str = "summary") -> dict[str, Any]:
    """A stored record: ``checked`` plus who and where from the transport, never from the payload."""
    rec = checked(raw, now=now, words=words)
    rec.update(machine=machine, person=person, source=source if source in SOURCES else "import",
               received=stamp(dt.datetime.fromtimestamp(now, dt.UTC)))
    return rec


def claims_other(raw: Any, *, machine: str, person: str | None) -> bool:
    """Whether a payload names another person or machine than the one its token is for (counted, never used)."""
    if not isinstance(raw, dict):
        return False
    said = [raw, raw.get("agent"), raw.get("where")]
    named = {(k, str(d[k])) for d in said if isinstance(d, dict) for k in ("machine", "person") if d.get(k)}
    return any((k == "machine" and v != machine) or (k == "person" and v != person) for k, v in named)


def lines(body: bytes, content_type: str) -> list[Any]:
    """The events of a post: a JSON array (or one object), or JSON lines. Each is a dict or a ``Refused`` naming its
    line. More than ``MAX_EVENTS_PER_POST`` is ``TooMany``."""
    text = body.decode("utf-8", "replace")
    out: list[Any] = []
    if content_type == "application/x-ndjson":
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                out.append(Refused(f"line {n} is not JSON"))
    else:
        try:
            doc = json.loads(text or "[]")
        except ValueError as exc:
            raise ValueError("the body is not JSON: send a JSON array of events, or JSON lines") from exc
        out = doc if isinstance(doc, list) else [doc]
    if len(out) > MAX_EVENTS_PER_POST:
        raise TooMany(f"at most {MAX_EVENTS_PER_POST} events in one post")
    return out


def schema() -> dict[str, Any]:
    """dev-event/1 as a JSON Schema, served at GET /api/devlive/contract."""
    s, i = {"type": "string"}, {"type": "integer", "minimum": 0, "maximum": MAX_COUNT}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "rihmasto:dev-event/1",
            "title": "dev-event/1", "type": "object", "required": ["v", "id", "at", "event", "agent"],
            "properties": {
                "v": {"const": 1}, "id": {"type": "string", "pattern": ID.pattern.rstrip("\\Z") + "$"},
                "at": {"type": "string", "format": "date-time"}, "event": {"enum": list(EVENTS)},
                "agent": {"type": "object", "required": ["harness"],
                          "properties": {"harness": {"type": "string", "pattern": "^[a-z0-9._-]{1,40}$"},
                                         "session": s, "version": s,
                                         "reporter": {"enum": list(REPORTERS)}}},
                "where": {"type": "object", "properties": {"cwd": {"type": "string", "maxLength": 400},
                                                           "project": s}},
                "what": {"type": "object", "properties": {
                    "summary": s, "tool": s, "target": s, "count": i, "name": s,
                    "files": {"type": "array", "maxItems": 20, "items": {"type": "string", "maxLength": 200}},
                    "test": {"type": "object", "properties": {"command": s, "outcome": {"enum": list(OUTCOMES)},
                                                              "passed": i, "failed": i}},
                    "git": {"type": "object"}, "ide": {"type": "object", "properties": {"app": s, "folder": s}}}}},
            "x-rules": {"keep_days": KEEP_DAYS, "skew_seconds": SKEW_S, "max_events_per_post": MAX_EVENTS_PER_POST,
                        "summary_characters": 140, "unknown_fields": "dropped and counted"}}


__all__ = ["EVENTS", "KEEP_DAYS", "MAX_EVENTS_PER_POST", "Refused", "TooMany", "checked", "claims_other", "folder",
           "lines", "normalise", "schema"]
