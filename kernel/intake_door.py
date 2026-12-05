"""The one outside intake door, ``/i/`` (C6): tools on other machines send Rihmasto what they saw.

Served by the cockpit beside the reviewer's ``/r/`` and the reply links' ``/x/``, outside the API, with its own
policy, and reached from another machine only through the cockpit's one trusted https front (``--public-origin``):
the server's Host check holds as for every other request. Each path is a ``Call`` in ``CALLS``, which areas fill in
their own marked blocks below (the development relay's events and logs, insights pushed). For every call:

- **POST only**: any other method gets 405;
- **a scoped token** (kernel/scoped_tokens.py) of the call's kind, read from ``X-Rihmasto-Token`` first (a sign-in
  proxy in front of the cockpit may own ``Authorization``). Only when that header is absent, and only for a kind
  that allows it (an OpenTelemetry exporter can send no other header), ``Authorization: Bearer <prefix>…``;
- **refused tries are counted per client address**, in this door's own counter (a misconfigured relay must not
  lock a reviewer at the same address out of ``/r/``): past ``TRIES_PER_MINUTE`` a refused try waits (429);
- a request that carries an ``Origin`` must come from this server's own origin (403); the body is at most the call's
  cap (``MAX_BODY``, 256 KB; 413) of one of its content types (415).

A handler gets ``(factory, token row, body bytes, content type)`` and returns ``(status, answer)``. A ValueError is a
400 with its words; anything else is a 500 with a plain line, its reason in the server's log only.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from kernel import ask_page, hitl_page, scoped_tokens

PREFIX = "/i/"
MAX_BODY = 256 * 1024
HEADER = "X-Rihmasto-Token"
TRIES_PER_MINUTE = 20
JSON = ("application/json",)

Handler = Callable[[Any, dict[str, Any], bytes, str], tuple[int, dict[str, Any]]]


@dataclass(frozen=True)
class Call:
    kind: str                                  # the scoped_tokens kind it takes
    handler: Handler
    types: tuple[str, ...] = JSON              # content types it takes
    max_body: int = MAX_BODY
    what: str = ""                             # one line: what a tool sends here


CALLS: dict[str, Call] = {}


def register(path: str, call: Call) -> None:
    """Add ``path`` (under ``/i/v1/``) to ``CALLS``; a path taken twice is refused."""
    if not path.startswith(PREFIX + "v1/") or path in CALLS or path.endswith("/"):
        raise ValueError(f"an intake path is /i/v1/<name>, once: {path!r}")
    CALLS[path] = call


# Each area registers its calls between its own two markers (kernel/devlive_intake.py, kernel/insight_import/push.py).
# >>> dev: development as it happens: /i/v1/events and /i/v1/logs (FR-DEV3)
__import__("kernel.devlive_intake")   # registers /i/v1/events and /i/v1/logs (kernel/devlive_intake.py)
# <<< dev

# >>> ins: insights from elsewhere: /i/v1/insights and /i/v1/insights/status (FR-INS4)
register("/i/v1/insights", Call(kind="insight_push", types=("application/json", "text/markdown"), max_body=64 * 1024,
                                handler=lambda *a: __import__("kernel.insight_import.push",
                                                              fromlist=["pushed"]).pushed(*a),
                                what="insights a tool pushes to one project's feed, unvetted until a person accepts"))
register("/i/v1/insights/status", Call(kind="insight_push", max_body=8 * 1024,
                                       handler=lambda *a: __import__("kernel.insight_import.push",
                                                                     fromlist=["status_of"]).status_of(*a),
                                       what="what became of the insights this token's feed pushed"))
# <<< ins

# >>> w5-agent-delivery-asks: /i/v1/asks (FR-XAG2), /i/v1/nudges/pull and /i/v1/nudges/answer (FR-RMN1)
register("/i/v1/asks", Call(kind="ask_inbox", max_body=8 * 1024,
                            handler=lambda *a: __import__("kernel.ask_inbox", fromlist=["x"]).door_pending(*a),
                            what="the open asks to this token's agent at its place, each marked delivered"))
register("/i/v1/asks/answer", Call(kind="ask_inbox", max_body=16 * 1024,
                                   handler=lambda *a: __import__("kernel.ask_inbox", fromlist=["x"]).door_answer(*a),
                                   what="the agent's answer to one of its asks, filed in the project's channel"))
register("/i/v1/nudges/pull", Call(kind="nudge_pull", max_body=8 * 1024,
                                   handler=lambda *a: __import__("kernel.nudge_pull", fromlist=["x"]).door_pull(*a),
                                   what="a remote hook's beat: the nudges and asks for its session, as hook output"))
register("/i/v1/nudges/answer", Call(kind="nudge_pull", max_body=16 * 1024,
                                     handler=lambda *a: __import__("kernel.nudge_pull", fromlist=["x"]).door_answer(*a),
                                     what="the agent's reply to a nudge delivered on its machine"))
# <<< w5-agent-delivery-asks


def ours(path: str) -> bool:
    p = urlsplit(path).path
    return p == "/i" or p.startswith(PREFIX)


class _Tries:
    """Refused tries per client address in the last minute, in memory, for one server process."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.lock = threading.Lock()
        self.by: dict[str, list[float]] = {}

    def waiting(self, addr: str) -> bool:
        now = time.monotonic()
        with self.lock:
            recent = [t for t in self.by.get(addr, []) if now - t < 60]
            self.by[addr] = recent
            return len(recent) >= self.per_minute

    def refused(self, addr: str) -> None:
        now = time.monotonic()
        with self.lock:
            self.by.setdefault(addr, []).append(now)
            if len(self.by) > 10000:
                for old in [k for k, v in self.by.items() if not any(now - t < 60 for t in v)]:
                    self.by.pop(old, None)


TRIES = _Tries(TRIES_PER_MINUTE)


def token_of(handler: Any, kind: scoped_tokens.Kind | None) -> str:
    """The token a request carries: ``X-Rihmasto-Token`` (once); else, for a kind that allows it,
    ``Authorization: Bearer`` with that kind's prefix. Empty when there is none."""
    values = handler.headers.get_all(HEADER) or []
    if len(values) > 1:
        raise scoped_tokens.TokenRefused(f"send {HEADER} once")
    if values:
        return str(values[0]).strip()
    if kind is None or not kind.bearer:
        return ""
    scheme, _, raw = str(handler.headers.get("Authorization") or "").strip().partition(" ")
    raw = raw.strip()
    return raw if scheme.lower() == "bearer" and raw.startswith(kind.prefix) else ""


def _checked(handler: Any, call: Call, raw: bytes | None) -> tuple[int, str] | None:
    """The refusal of a request before its token is read, or None: (status, why)."""
    if not ask_page._origin_ok(handler):
        return 403, "this door takes a tool's own client, not a page of another site"
    ctype = (handler.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if ctype not in call.types:
        return 415, f"send Content-Type: {' or '.join(call.types)}"
    if raw is None or len(raw) > call.max_body:
        return 413, f"a body is at most {call.max_body // 1024} KB"
    return None


def _post(handler: Any, factory: Any, raw: bytes | None) -> tuple[int, dict[str, Any]]:
    call = CALLS.get(urlsplit(handler.path).path)
    if call is None:
        return 404, {"error": "not found"}
    refused = _checked(handler, call, raw)
    if refused:
        return refused[0], {"error": refused[1]}
    addr = hitl_page.client_of(handler)
    if TRIES.waiting(addr):
        return 429, {"error": "Too many refused tries. Wait a minute."}
    try:
        row = scoped_tokens.redeem(factory, token_of(handler, scoped_tokens.KINDS.get(call.kind)), kinds=(call.kind,))
    except scoped_tokens.TokenRefused as exc:
        if exc.status != 429:
            TRIES.refused(addr)
        return exc.status, {"error": str(exc)}
    ctype = (handler.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    try:
        return call.handler(factory, row, raw or b"", ctype)
    except scoped_tokens.TokenRefused as exc:
        return exc.status, {"error": str(exc)}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:  # never shown: the tool gets a plain line, the server's log the reason
        sys.stderr.write(f"intake door: {type(exc).__name__}: {exc}\n")
        return 500, {"error": "Something went wrong on the cockpit's side. Try again in a moment."}


def serve(handler: Any, factory: Any, raw: bytes | None = None) -> None:
    if handler.command != "POST":
        return ask_page._json(handler, 405, {"error": "POST to a path under /i/v1/ with the token in " + HEADER})
    status, out = _post(handler, factory, raw)
    return ask_page._json(handler, status, out)
