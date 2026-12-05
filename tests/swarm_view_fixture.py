"""The swarm view's tests (FR-SWV1, FR-SWM2): a project adopted from a folder with Claude Code sessions in it
(tests/test_swarm.py ``SwarmCase``), and helpers that record what the swarm reads: a hand-off given some hours ago, a
hook's presence heard some minutes ago, a run that failed today, a nudge. Generic names only."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SID2, SwarmCase, tree  # noqa: E402,F401

from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_hook, session_usage  # noqa: E402
from kernel.swarm import _iso  # noqa: E402

PERSON = "Aino Example"


stamp = _iso          # a moment as the records write it


INSTALLED = {"claude-code": True, "cursor": False, "codex": False, "opencode": False, "agy": False}


class ViewCase(SwarmCase):
    def setUp(self) -> None:
        super().setUp()
        session_usage.clear_cache()
        here = mock.patch("kernel.agent_sessions.installed", return_value=dict(INSTALLED))   # never this machine's
        here.start()
        self.addCleanup(here.stop)

    def ago(self, **delta: float) -> str:
        return stamp(self.now - dt.timedelta(**delta))

    def handoff(self, hours_ago: float, change: str | None = "T-012", to: str = "claude-code",
                via: str = "copy") -> dict[str, Any]:
        """A hand-off as kernel/agent_bridge.py records one, given ``hours_ago``."""
        self.clock.advance(hours=-hours_ago)
        try:
            msg = ch.post(self.p, author=ch.person(PERSON, "developer"), kind="handoff",
                          text=f"Handed off to {to}", refs={"tasks": [change] if change else []})
            self.p.log("agent_handoff", {"to": to, "via": via, "person": PERSON, "persona": "developer",
                                         "change": change, "sha256": "1" * 64, "message": msg["id"]})
        finally:
            self.clock.advance(hours=hours_ago)
        return msg

    def presence(self, sid: str, minutes_ago: float, *, waiting: bool = False, event: str = "PostToolUse",
                 note: str | None = None) -> None:
        """What Rihmasto's hook keeps for a session, heard ``minutes_ago``."""
        path = agent_hook.presence_path(self.p.path("."), sid)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"harness": "claude-code", "session": sid, "event": event, "at": self.ago(minutes=minutes_ago),
               "first_at": self.ago(minutes=minutes_ago + 5), "cwd": str(self.main), "beats": 3,
               "waiting": waiting, "ended": False}
        if note:
            doc["note"] = note
        path.write_text(json.dumps(doc), encoding="utf-8")

    def failed_run(self, outcome: str = "failed") -> None:
        """An automation run recorded today with ``outcome`` (Health's cause decides a setup gap is not one)."""
        self.p.log("automation_ran", {"automation": "nightly-tests", "outcome": outcome, "summary": "the suite ran",
                                      "person": "Rihma", "persona": "developer"})

    def usage_rows(self, path: Path, rows: list[dict[str, Any]]) -> None:
        """Assistant turns with token usage appended to a session file."""
        with path.open("a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")


def turn(at: str, *, mid: str | None, model: str = "claude-test-model", inp: int = 100, out: int = 50,
         cache_read: int = 1000, cache_write: int = 10, req: str | None = None) -> dict[str, Any]:
    """One assistant row as Claude Code writes it (the same message id once per content block)."""
    msg: dict[str, Any] = {"role": "assistant", "model": model, "content": [{"type": "text", "text": "ok"}],
                           "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cache_read,
                                     "cache_creation_input_tokens": cache_write}}
    if mid:
        msg["id"] = mid
    row: dict[str, Any] = {"type": "assistant", "timestamp": at, "message": msg}
    if req:
        row["requestId"] = req
    return row


def serve(case: ViewCase) -> Any:
    """The cockpit on the case's factory, signed in; returns its ``call(method, path, body)``."""
    import threading

    from test_cockpit import CockpitTestCase, FakeRunner

    from cockpit.server import make_server

    server_case = CockpitTestCase("call")
    server, boot = make_server(case.factory, 0, runner=FakeRunner())
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    case.addCleanup(thread.join, 5)
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    server_case.server, server_case.origin = server, server.origin
    status, body, _ = server_case.call("POST", "/auth", {"bootstrap": boot}, token=None)
    server_case.token = body["token"]
    return server_case.call
