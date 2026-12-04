"""Rihmasto's remote hook: a coding agent on another machine hears nudges (FR-RMN1). One standard-library file.

Copy it to the machine where the agent works
(``rihmasto agent-delivery remote-hook > ~/.rihmasto/nudge_remote_hook.py``)
and add it to the project folder's ``.claude/settings.local.json`` hooks there, one command per event::

    python ~/.rihmasto/nudge_remote_hook.py --pid <project> --harness claude-code --event PostToolUse

It reads the hook's event (JSON on stdin: ``session_id``, ``cwd``), takes ``RIHMA_PULL_TOKEN`` and ``RIHMA_COCKPIT``
(the cockpit's https front) from the environment, never from a file, and asks the cockpit's intake door
(``POST /i/v1/nudges/pull``) for the nudges waiting for this session. What comes back is printed as the hook's own
output, so the agent reads it at its next step (or before it stops). On ``PostToolUse`` it asks at most once a
minute; on ``SessionStart``, ``UserPromptSubmit`` and ``Stop`` always. It never stands in the agent's way: whatever
fails (no token, the cockpit down, a timeout of 3 seconds) it prints nothing and exits 0. It never prints the token.
Python 3.8 or later; https only (http on this machine's loopback address); a redirect is never followed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

TIMEOUT_S = 3
EVERY_S = 60
ALWAYS = ("SessionStart", "UserPromptSubmit", "Stop")
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise urllib.error.HTTPError(req.full_url, code, "a redirect is not followed", headers, fp)


def allowed(url: str) -> bool:
    """https, or http on this machine's own loopback address."""
    parts = urlsplit(url)
    return parts.scheme == "https" or (parts.scheme == "http" and (parts.hostname or "") in LOOPBACK)


def _stamp_path(session: str) -> str:
    safe = "".join(c for c in session if c.isalnum() or c == "-")[:64] or "unknown"
    return os.path.join(tempfile.gettempdir(), "rihmasto-remote-hook-" + safe)


def due(event: str, session: str, now: float) -> bool:
    """Whether to ask now: always at a start, a prompt or a stop; at most once a minute on a tool call."""
    if event in ALWAYS:
        return True
    path = _stamp_path(session)
    try:
        if now - os.path.getmtime(path) < EVERY_S:
            return False
    except OSError:
        pass
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(str(int(now)))
    except OSError:
        pass
    return True


def call(base: str, path: str, token: str, body: dict) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "X-Rihmasto-Token": token})
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(req, timeout=TIMEOUT_S) as resp:
        got = json.loads(resp.read(1_000_000).decode("utf-8"))
    return got if isinstance(got, dict) else {}


def run(argv: list, stdin, stdout, environ: dict, now: float | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nudge_remote_hook")
    ap.add_argument("--pid", required=True)
    ap.add_argument("--harness", default="claude-code")
    ap.add_argument("--event", required=True)
    a = ap.parse_args(argv)
    try:
        raw = stdin.read(1_000_000)
        payload = json.loads(raw) if raw.strip() else {}
        payload = payload if isinstance(payload, dict) else {}
        token, base = environ.get("RIHMA_PULL_TOKEN", ""), environ.get("RIHMA_COCKPIT", "")
        session = str(payload.get("session_id") or "")
        if not token or not base or not allowed(base) or not session:
            return 0
        if not due(a.event, session, time.time() if now is None else now):
            return 0
        got = call(base, "/i/v1/nudges/pull", token, {"project": a.pid, "harness": a.harness, "session": session,
                                                      "event": a.event, "cwd": str(payload.get("cwd") or "")[:400]})
        out = got.get("output")
        if isinstance(out, dict) and out:
            stdout.write(json.dumps(out))
    except Exception as exc:  # noqa: BLE001 - a hook never stands in the agent's way
        sys.stderr.write("rihmasto remote hook: " + type(exc).__name__ + "\n")
    return 0


def main() -> int:
    return run(sys.argv[1:], sys.stdin, sys.stdout, dict(os.environ))


if __name__ == "__main__":
    sys.exit(main())
