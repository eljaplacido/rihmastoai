"""The world the organic board's browser tests share (FR-OBD1): a project made of a main repository and a run folder
kept as a part (tests/status_fakes.py), with a Claude Code session that ran in the main folder, a fake GitHub command
line (never the real one), the cockpit served in this process. Only tests/test_ui_board_*.py and
tests/test_ui_scan_*.py import it; it starts no browser itself.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_sessions, board_more_cards, project_origin, project_scan  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

SLUG = "example-org/bookings"
ISSUES = [{"number": 12, "title": "Export breaks on leap days", "labels": [], "assignees": [],
           "updatedAt": "2026-12-01T09:00:00Z", "url": "https://github.com/example-org/bookings/issues/12"}]
PRS = [{"number": 15, "title": "Add the device token", "labels": [], "assignees": [{"login": "mira"}],
        "updatedAt": "2026-12-01T11:00:00Z", "url": "https://github.com/example-org/bookings/pull/15"}]


def fake_gh(argv: list[str]) -> tuple[int, str]:
    return 0, json.dumps(PRS if argv[1] == "pr" else ISSUES)


class BoardUiCase(test_hitl_ui.LoopUiTest):
    """Signed in as the drive's person; ``scanned`` says whether the project is scanned before the test."""
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None
    scanned = True
    hosted = False

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-board-")).resolve()
        cls.now = dt.datetime.now(dt.UTC)
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock(cls.now.strftime("%Y-%m-%dT%H:%M:%SZ")))
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        board_more_cards.clear_cache()
        cls.project, cls.main, cls.part, cls.home = sf.project(cls.factory, cls.tmp / "src")
        cls.agents = cls.tmp / "agents"
        (cls.agents / ".claude" / "projects").mkdir(parents=True)
        origin = {"slug": SLUG, "why": None} if cls.hosted else {"slug": None,
                                                                 "why": "its origin is a folder with no remote"}
        cls.patches = [mock.patch.dict(os.environ, {project_scan.SESSIONS_HOME: str(cls.home),
                                                    "RIHMA_AGENTS_HOME": str(cls.agents)}),
                       mock.patch.dict(board_more_cards.RUNNER, {"gh": fake_gh}),
                       mock.patch("kernel.project_origin.github_repo", return_value=origin)]
        for p in cls.patches:
            p.start()
        cls.prepare()
        if cls.scanned:
            project_scan.scan(cls.project, home=cls.home, person="Dana Example", persona="developer")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def prepare(cls) -> None:
        """More of the world, before the scan (a test class's own)."""

    @classmethod
    def tearDownClass(cls):
        for p in reversed(getattr(cls, "patches", [])):
            p.stop()
        board_more_cards.clear_cache()
        super().tearDownClass()

    def board(self, query: str = "") -> None:
        b, pid = self.browser, self.project.pid
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/ledger"})   # away, so the Board draws anew
        b.wait("!document.querySelector('.ob-board') && !document.querySelector('.ob-card')", "another view")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/board{query}"})
        b.wait("!!document.querySelector('.ob-card')", "the organic board's cards")

    def overview(self) -> None:
        b, pid = self.browser, self.project.pid
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/ledger"})
        b.wait("!document.querySelector('.ps-card')", "another view")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/overview"})
        b.wait("!!document.querySelector('.ps-card')", "the Project status card")

    def drawer_text(self) -> str:
        self.browser.wait("!!document.querySelector('#td-drawer[open]')", "the drawer")
        return self.browser.eval("document.querySelector('#td-drawer').textContent")

    def close_drawer(self) -> None:
        self.browser.click('#td-drawer [data-key="td:close"]', what="Close the drawer")

    def start(self, mode: str = "dark", label: str = "Dark") -> None:
        self.step("sign in")
        self.sign_in()
        self.theme(mode, label)


__all__ = ["BoardUiCase", "ISSUES", "PRS", "SLUG"]
