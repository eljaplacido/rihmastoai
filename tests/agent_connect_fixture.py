"""A factory and a coding agent's home for the agent-connect tests (FR-SWM2): a project adopted from a folder, the
person's stand-in home (``RIHMA_AGENTS_HOME``), and helpers that write what each tool keeps there. Every folder,
session and id is invented inside a temporary folder; nothing reads the person's own home.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import agent_sessions, project_origin  # noqa: E402
from kernel.local_agents import _cursor_slug  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
WHO = {"person": "Dana Example", "persona": "developer"}


def cursor_transcript(home: Path, folder: Path, sid: str, todos: list[tuple[str, str, str]]) -> Path:
    """A Cursor agent transcript for ``folder`` with one to-do call (id, content, status)."""
    path = home / ".cursor" / "projects" / _cursor_slug(folder) / "agent-transcripts" / sid / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"role": "user", "message": {"content": [{"type": "text", "text": "Start the cart"}]}},
            {"role": "assistant", "message": {"content": [{"type": "tool_use", "name": "TodoWrite", "input": {
                "merge": False, "todos": [{"id": i, "content": c, "status": s} for i, c, s in todos]}}]}}]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def codex_rollout(home: Path, cwd: Path, sid: str, last: dt.datetime) -> Path:
    """A Codex session (``~/.codex/sessions/<y>/<m>/<d>/rollout-...-<id>.jsonl``) started in ``cwd``."""
    day = home / ".codex" / "sessions" / last.strftime("%Y") / last.strftime("%m") / last.strftime("%d")
    day.mkdir(parents=True, exist_ok=True)
    path = day / f"rollout-{last.strftime('%Y-%m-%dT%H-%M-%S')}-{sid}.jsonl"
    at = last.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    rows = [{"timestamp": at, "type": "session_meta", "payload": {"id": sid, "cwd": str(cwd)}},
            {"timestamp": at, "type": "event_msg", "payload": {"type": "user_message", "message": "add the cart"}}]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8", newline="\n")
    os.utime(path, (last.timestamp(), last.timestamp()))
    return path


class ConnectCase(FactoryTestCase):
    """A project "Shop" adopted from ``work/shop``, a stand-in home, and a fixed clock at now."""

    def setUp(self) -> None:
        super().setUp()
        self.now = now_utc()
        self.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory = Factory(self.tmp / "home", clock=self.clock)
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        self.agent_home = self.tmp / "person"
        (self.agent_home / ".claude" / "projects").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.agent_home),
                                           "APPDATA": str(self.tmp / "appdata"),
                                           "LOCALAPPDATA": str(self.tmp / "localappdata"),
                                           "XDG_DATA_HOME": str(self.tmp / "xdg")})
        env.start()
        self.addCleanup(env.stop)
        self.main = self.tmp / "work" / "shop"
        self.main.mkdir(parents=True)
        self.p = self.adopted("Shop", self.main)

    def adopted(self, title: str, folder: Path) -> object:
        p = self.new(title=title)
        p.update_meta(source_kind="adopted", upstream=str(folder))
        p.write("adopted.json", {"source": str(folder), "source_kind": "path"})
        return p

    def session(self, cwd: Path, sid: str = SID, minutes_ago: int = 1, **kw) -> Path:
        return claude_session(self.agent_home, cwd, sid, started=self.now - dt.timedelta(hours=2),
                              last=self.now - dt.timedelta(minutes=minutes_ago), **kw)

    def fresh(self, project: object = None) -> dict:
        agent_sessions.clear_cache()
        project_origin.clear_cache()
        return agent_sessions.sessions(project or self.p, fresh=True)


class ServedCase(ConnectCase):
    """ConnectCase with the cockpit served on this factory: ``call`` as tests/test_cockpit.py's."""

    def setUp(self) -> None:
        super().setUp()
        import threading

        from test_cockpit import FakeRunner

        from cockpit.server import make_server

        self.server, boot = make_server(self.factory, 0, runner=FakeRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.origin = self.server.origin
        self.token = None
        status, body = self.call("POST", "/auth", {"bootstrap": boot})
        self.assertEqual(status, 200, body)
        self.token = body["token"]

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        import urllib.error
        import urllib.request

        headers = {"Content-Type": "application/json", "Origin": self.origin}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.origin + path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=60) as res:
                return res.status, json.loads(res.read() or b"null")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"null")


__all__ = ["SID", "WHO", "ConnectCase", "ServedCase", "codex_rollout", "cursor_transcript", "now_utc"]
