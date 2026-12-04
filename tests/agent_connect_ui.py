"""The browser tests' shared world for the swarm's controls (FR-SWM2, FR-QRM1, FR-DEO1): headless Chrome over the
DevTools protocol, as tests/test_ui_swarm.py. A project "Tool loans" adopted from a folder with one Claude Code
session in a stand-in home (``RIHMA_AGENTS_HOME``), a second project "Room bookings" with its own folder, and the
cockpit served on them. Never a real agent, never the person's own home. Skipped when Chrome is not installed.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from swarm_fixture import claude_session, now_utc  # noqa: E402
from test_ui_drive import PERSON, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_hook_fast, agent_sessions, project_origin  # noqa: E402
from kernel.store import Factory  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
LANE = "claude-code:" + SID[:8]


class AgentConnectUi(test_hitl_ui.LoopUiTest):
    """The world above; ``minutes_ago`` is how long ago the session was last active (0: it runs now)."""

    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None
    minutes_ago = 0

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-agents-")).resolve()
        cls.agent_home = cls.tmp / "person"
        (cls.agent_home / ".cursor").mkdir(parents=True)
        cls.env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(cls.agent_home),
                                               "XDG_DATA_HOME": str(cls.tmp / "xdg")})
        cls.env.start()
        cls.no_claude = mock.patch("kernel.ide_connect._find", return_value=None)   # never the real `claude mcp add`
        cls.no_claude.start()
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        cls.folder = cls.tmp / "work" / "loans"
        cls.folder.mkdir(parents=True)
        cls.rooms = cls.tmp / "work" / "rooms"
        cls.rooms.mkdir(parents=True)
        cls.factory = Factory(cls.tmp / "home")
        cls.project = cls.adopt("Tool loans", cls.folder)
        cls.other = cls.adopt("Room bookings", cls.rooms)
        now = now_utc()
        claude_session(cls.agent_home, cls.folder, SID, started=now - dt.timedelta(hours=2),
                       last=now - dt.timedelta(minutes=cls.minutes_ago), title="Add the loan form")
        cls.more_world()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def adopt(cls, title: str, folder: Path):
        p = cls.factory.new_project(title, mode="assume", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(folder))
        p.write("adopted.json", {"source": str(folder), "source_kind": "path"})
        return p

    @classmethod
    def more_world(cls) -> None:
        """What one test adds to the world before the cockpit is served."""

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "server", None):
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join(5)
        for p in ("env", "no_claude"):
            if getattr(cls, p, None):
                getattr(cls, p).stop()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def sign_in(self, persona: str = "developer") -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out')"
               " && !!document.querySelector('#grid .widget')", "the signed-in dashboard")
        self.switch_person(PERSON, persona)

    def switch_person(self, name: str, persona: str = "developer") -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.eval("document.querySelector('#person').value = ''; true")
        b.type("#person", name)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(name)}", "the person chip")

    def open_swarm(self, pid: str, ready: str) -> None:
        agent_sessions.clear_cache()
        target = f"#/p/{pid}/swarm"
        if self.browser.eval(f"location.hash === {json.dumps(target)}"):
            self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
            self.browser.wait("!!document.querySelector('#grid')", "Home")
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{target}"})
        self.browser.wait(ready, "the swarm")

    def open_drawer(self, lane: str = LANE) -> None:
        self.browser.click(f'[data-key="sw-open:{lane}"]', what="the session")
        self.browser.wait("!!document.querySelector('#td-drawer')", "the session's drawer")

    def modal_has(self, words: str, what: str) -> None:
        self.browser.wait(f"(document.querySelector('#modal') || {{}}).textContent?.includes({words!r})", what)

    def hook(self, event: str, payload: dict | None = None, harness: str = "claude-code") -> str:
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.project.pid, "--harness", harness,
                                  "--event", event],
                                 stdin=io.StringIO(json.dumps(payload or {"session_id": SID, "cwd": str(self.folder)})))
        return out.getvalue()


__all__ = ["LANE", "SID", "AgentConnectUi"]
