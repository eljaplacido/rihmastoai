"""FR-SWM1 in a real browser (headless Chrome over the DevTools protocol): the agent swarm of a project.

A project adopted from a folder has one running Claude Code session (a fixture coding agent's home, never a real
one) with its own to-do list. The Swarm shows it as its own lane and roster row, saying it cannot hear a nudge (copy
only); the row opens the session's drawer with its to-do list. Connect it lists the file it writes and, confirmed,
writes Rihmasto's live hooks into the folder's own git-ignored settings, keeping the owner's own hook. A nudge sent
to the session shows as sent; the hook the session runs takes it (simulated by running the hook as Claude Code
would) and the tracker says delivered, to which session, by which hook; the agent's reply makes it answered. A
project whose folder is not on this computer says so in words, with what to do. The Agent activity page shows every
project's reach as one grid. Dark at 1440 px, light at 390 px; after every step no console error, failed request or
CSP violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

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
from test_ui_drive import QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_hook_fast, agent_sessions, project_origin  # noqa: E402
from kernel.store import Factory  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"


class SwarmUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-swarm-")).resolve()
        cls.agent_home = cls.tmp / "person"
        cls.env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(cls.agent_home)})
        cls.env.start()
        cls.no_claude = mock.patch("kernel.ide_connect._find", return_value=None)   # never the real `claude mcp add`
        cls.no_claude.start()
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        cls.folder = cls.tmp / "work" / "loans"
        (cls.folder / ".claude").mkdir(parents=True)
        (cls.folder / ".claude" / "settings.local.json").write_text(json.dumps({"hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": "node own-start.mjs"}]}]}}), encoding="utf-8")
        cls.factory = Factory(cls.tmp / "home")
        cls.project = cls.factory.new_project("Tool loans", mode="assume", maturity="demo")
        cls.project.update_meta(source_kind="adopted", upstream=str(cls.folder))
        cls.project.write("adopted.json", {"source": str(cls.folder), "source_kind": "path"})
        cls.other = cls.factory.new_project("Room bookings", mode="assume", maturity="demo")
        cls.other.update_meta(source_kind="adopted", upstream=str(cls.tmp / "elsewhere" / "rooms"))
        now = now_utc()
        claude_session(cls.agent_home, cls.folder, SID, started=now - dt.timedelta(hours=1), last=now,
                       todos=[("Write the loan form", "completed"), ("Test the loan form", "in_progress")],
                       touched=[cls.folder / "app.py"], title="Add the loan form")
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

    def open_swarm(self, pid: str, ready: str) -> None:
        b = self.browser
        agent_sessions.clear_cache()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/swarm"})
        b.wait(ready, "the swarm")

    def repaint(self) -> None:
        agent_sessions.clear_cache()
        self.browser.click('[data-key="sw-window:7d"]', what="7 days")

    def hook(self, event: str) -> None:
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.project.pid, "--harness",
                                  "claude-code", "--event", event],
                                 stdin=io.StringIO(json.dumps({"session_id": SID, "cwd": str(self.folder)})))
        return out.getvalue()

    def test_FR_SWM1_AC_9_lanes_drawer_connect_nudge_delivered_answered_and_missing_data_dark_light_wide_narrow(self):
        b, pid, row = self.browser, self.project.pid, '[data-key="sw-lead:claude-code:1a2b3c4d"]'   # its lead (SWV1)
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the session as its own lane and row, dark and wide")
        self.open_swarm(pid, f"!!document.querySelector('{row}')")
        said = b.eval(f"document.querySelector('{row}').textContent")
        self.assertIn("Add the loan form", said)
        self.assertIn("Copy only", said)
        self.assertTrue(b.eval("!!document.querySelector('.tl-track[data-row=\"claude-code:1a2b3c4d\"]')"))
        self.assertIn("active now", b.eval("document.querySelector('.sw-kpis').textContent"))
        self.fits()
        self.step("the session's drawer: its to-do list")
        b.click('[data-key="sw-open:claude-code:1a2b3c4d"]', what="the session")
        b.wait("(document.querySelector('#td-drawer .sw-todos') || {}).textContent?.includes('Test the loan form')",
               "the to-do list in the drawer")
        b.click('[data-key="td:close"]', what="Close")
        self.step("Connect it writes the live hooks and keeps the owner's own")
        b.click(f'{row} [data-key="sw-fix-connect:claude-code:1a2b3c4d"]', what="Connect it")
        b.wait("(document.querySelector('#modal') || {}).textContent?.includes('settings.local.json')",
               "the confirmation with the file it writes")
        b.click('[data-key="sw-connect-go"]', what="Connect it in the confirmation")
        self.toast("1 applied", "connected")
        kept = json.loads((self.folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["hooks"]["SessionStart"][0]["hooks"][0]["command"], "node own-start.mjs")
        self.assertIn("agent_hook_fast.py", kept["hooks"]["PostToolUse"][0]["hooks"][0]["command"])
        self.step("a nudge to the session: sent")
        self.repaint()
        b.wait(f"(document.querySelector('{row}') || {{}}).textContent?.includes('Hears you next session')",
               "the session predates the hooks")
        b.click(f'[data-key="sw-nudge:claude-code:1a2b3c4d"]', what="Nudge")
        b.type('[data-key="sw-text"]', "What is left on the loan form?")
        b.click('[data-key="sw-send"]', what="Send")
        self.toast("N-0001 sent to Claude Code session 1a2b3c4d", "sent")
        self.repaint()
        b.wait("(document.querySelector('[data-key=\"sw-track:N-0001\"]') || {}).textContent?.includes('not delivered yet')",
               "the nudge sent, not delivered")
        self.step("the session's hook takes it: delivered, then the agent answers")
        self.assertIn("additionalContext", self.hook("PostToolUse"))
        nudge_msg = json.loads(self.project.path("agent_mailbox.json").read_text(encoding="utf-8"))["nudges"][0]
        self.repaint()
        b.wait("(document.querySelector('[data-key=\"sw-track:N-0001\"]') || {}).textContent?.includes("
               "'PostToolUse hook, session 1a2b3c4d')", "delivered by the hook")
        ch.post(self.project, author=ch.agent("claude-code", "Aino", "developer"), kind="answer",
                text="Only the loan form test is left.", refs={"message": nudge_msg["message"]})
        self.repaint()
        b.wait("(document.querySelector('[data-key=\"sw-track:N-0001\"]') || {}).textContent?.includes('answered in')",
               "answered")
        self.step("a project whose folder is not here says so and what to do, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_swarm(self.other.pid, "(document.querySelector('.sw-said') || {}).textContent?.includes('Room bookings')"
                                        " && !!document.querySelector('.sw-agents')")
        said = b.eval("document.querySelector('.sw-view').textContent")
        self.assertIn("is not on this computer", said)
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"sw-cannot-ask\"]')"))
        self.fits()
        self.step("every project's reach on Agent activity")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/agents"})
        b.wait("!!document.querySelector('.sw-matrix .nvs-grid')", "the reach grid")
        self.assertIn("Tool loans", b.eval("document.querySelector('.sw-matrix').textContent"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
