"""The world the browser tests of work and asks delivered to agents share (FR-SWM2-AC-5/6, FR-HOF1, FR-XAG2, FR-RMN1,
FR-LND1-AC-10): a project adopted from a folder with three tasks, one running Claude Code session in that folder (a
fixture coding agent's home, never a real one), a machine on the machines list, and the cockpit serving it. The
helpers are test_hitl_ui.LoopUiTest's (step, check, fits, theme, size, toast), with signing in as a chosen persona,
running the session's hook as Claude Code would, and calling the cockpit's intake door as a remote agent would.
Generic names only. Skipped when Chrome is not installed."""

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
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from delivery_fixture import CONTRACT  # noqa: E402
from swarm_fixture import claude_session, now_utc  # noqa: E402
from test_ui_drive import PERSON, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_hook_fast, agent_sessions, machines, project_origin  # noqa: E402
from kernel.store import Factory  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
LANE = "claude-code:" + SID[:8]
MACHINE = "gpu-box"
IT = {"person": "Ilkka Example", "persona": "it"}
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def has(selector: str, text: str) -> str:
    return f"(document.querySelector({json.dumps(selector)}) || {{}}).textContent?.includes({json.dumps(text)})"


class DeliveryUiBase(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None
    TITLE = "Add the cart page"   # the running session's title (a test names a task in it to make it the holder)

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-delivery-")).resolve()
        cls.agent_home = cls.tmp / "person"
        cls.env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(cls.agent_home)})
        cls.env.start()
        cls.no_claude = mock.patch("kernel.ide_connect._find", return_value=None)   # never the real `claude mcp add`
        cls.no_claude.start()
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        cls.folder = cls.tmp / "work" / "cart"
        (cls.folder / ".claude").mkdir(parents=True)
        cls.factory = Factory(cls.tmp / "home")
        cls.project = cls.factory.new_project("Cart", mode="assume", maturity="demo")
        cls.project.update_meta(source_kind="adopted", upstream=str(cls.folder))
        cls.project.write("adopted.json", {"source": str(cls.folder), "source_kind": "path"})
        cls.project.write("contract.json", CONTRACT)
        cls.project.write("tasks.json", {t["id"]: {"status": "pending"} for t in CONTRACT["tasks"]})
        cls.other = cls.factory.new_project("Room bookings", mode="assume", maturity="demo")
        now = now_utc()
        claude_session(cls.agent_home, cls.folder, SID, started=now - dt.timedelta(hours=1), last=now,
                       todos=[("Write the cart page", "in_progress")], touched=[cls.folder / "cart.py"],
                       title=cls.TITLE)
        machines.add(cls.factory, {"name": MACHINE, "reach": "https", "address": f"https://{MACHINE}.example.com",
                                   "os": "linux", "agents": ["claude-code"]}, **IT)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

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

    def sign_in_as(self, persona: str = "developer") -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out')"
               " && !!document.querySelector('#grid .widget')", "the signed-in dashboard")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def go(self, route: str, ready: str, what: str) -> None:
        agent_sessions.clear_cache()
        if self.browser.eval(f"location.hash === {json.dumps(route)}"):
            self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
            self.browser.wait("!!document.querySelector('#grid')", "Home")
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def open_task(self, tid: str) -> None:
        self.go(f"#/p/{self.project.pid}/tasks/{tid}",
                f"!!document.querySelector('[data-key=\"td-close\"]')"
                f" && (document.querySelector('#td-h') || {{}}).textContent?.includes({tid!r})",
                f"the panel of {tid}")

    def open_swarm(self) -> None:
        self.go(f"#/p/{self.project.pid}/swarm", f"!!document.querySelector('[data-key=\"sw-lead:{LANE}\"]')",
                "the swarm with the session's lane")

    def hook(self, event: str) -> str:
        """The session's own hook, run as Claude Code runs it; what it prints goes to the session."""
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.project.pid, "--harness",
                                  "claude-code", "--event", event],
                                 stdin=io.StringIO(json.dumps({"session_id": SID, "cwd": str(self.folder)})))
        return out.getvalue()

    def door(self, path: str, body: dict, token: str) -> tuple[int, dict]:
        """The cockpit's intake door, called as an agent on another machine calls it (its token in the header)."""
        req = urllib.request.Request(self.server.origin + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Rihmasto-Token": token})
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}")


__all__ = ["IT", "LANE", "MACHINE", "SID", "DeliveryUiBase", "has"]
