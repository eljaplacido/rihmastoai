"""FR-OBD1-AC-6: an active coding-agent session with no to-do list on the Board is one In progress card, read live.

A stand-in agents' home (RIHMA_AGENTS_HOME, as tests/test_swarm.py) holds Claude Code sessions whose working folder
is the project's own; the scan's own stand-in home (tests/status_fakes.py) is separate. Nothing reads the person's
own home.
"""

from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import (  # noqa: E402
    agent_sessions,
    board_live,
    board_more_cards,
    organic_board,
    project_origin,
    project_scan,
    status_chat,
)
from kernel.store import FixedClock  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
DANA = {"person": "Dana Example", "persona": "developer"}


class LiveCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.now = now_utc()
        self.factory.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        board_more_cards.clear_cache()
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.p, self.main, self.run, self.home = sf.project(self.factory, root)
        self.agents = self.tmp / "agents"
        (self.agents / ".claude" / "projects").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.agents)})
        env.start()
        self.addCleanup(env.stop)
        project_scan.scan(self.p, home=self.home, **DANA)

    def session(self, minutes_ago=1, todos=None, sid=SID):
        claude_session(self.agents, self.main, sid, started=self.now - dt.timedelta(hours=1),
                       last=self.now - dt.timedelta(minutes=minutes_ago), todos=todos, title="Wire the payments form")
        agent_sessions.clear_cache()

    def live(self):
        return [c for c in organic_board.board(self.p)["cards"] if c["source"]["kind"] == "agent_session"]


class LiveTest(LiveCase):
    def test_FR_OBD1_AC_6_an_active_session_without_a_to_do_list_is_one_live_in_progress_card(self):
        before = organic_board.board(self.p)["counts"]["in_progress"]
        self.session()
        cards = self.live()
        self.assertEqual(len(cards), 1)
        c = cards[0]
        self.assertEqual((c["column"], c["live"], c["session"], c["harness"]),
                         ("in_progress", True, SID, "claude-code"))
        self.assertEqual(c["status"], board_live.NO_LIST)
        self.assertEqual(c["title"], "Wire the payments form")
        self.assertEqual(c["branch"], "main")
        b = organic_board.board(self.p)
        self.assertEqual((b["live"], b["counts"]["in_progress"]), (1, before + 1))
        stored = project_scan.latest(self.p)["cards"]
        self.assertFalse([x for x in stored if x["source"]["kind"] == "agent_session"])     # never in the scan
        self.assertEqual(organic_board.find(self.p, c["id"])["session"], SID)               # the drawer finds it

    def test_FR_OBD1_AC_6_a_session_whose_to_dos_are_on_the_board_gets_no_second_card(self):
        self.session(todos=[("Wire the form", "in_progress")])
        scanned = [{"source": {"kind": "session_todo"}, "session": SID}]
        self.assertEqual(board_live.cards(self.p, scanned, dt.datetime.now(dt.UTC)), [])
        newer = board_live.cards(self.p, [], dt.datetime.now(dt.UTC))
        self.assertEqual(newer[0]["status"], board_live.NEWER)     # to-dos the scan has not read yet: said so

    def test_FR_OBD1_AC_6_an_ended_session_leaves_the_board(self):
        self.session(minutes_ago=40)
        self.assertEqual(self.live(), [])
        b = organic_board.board(self.p)
        self.assertEqual(b["live"], 0)
        self.assertIn("in_progress", b["counts"])                      # counted, never a missing column

    def test_FR_OBD1_AC_6_ask_rihma_names_the_live_session_with_the_swarm_as_next_step(self):
        self.session()
        out = status_chat.answer(self.factory, "what is in progress on the board?", self.p, "developer")
        self.assertIn("Wire the payments form", out["answer"])
        self.assertIn("1 active session read live", out["answer"])
        self.assertIn(f"#/p/{self.p.pid}/swarm", out["answer"])
        self.assertIn("TodoWrite", out["answer"])


if __name__ == "__main__":
    import unittest

    unittest.main()
