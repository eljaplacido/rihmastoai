"""FR-OBD1-AC-6 in a real browser (headless Chrome over the DevTools protocol): a live session on the Board.

The scanned stand-in project (tests/board_ui_base.py) and a Claude Code session working in its main folder now, with
no to-do list (a fixture agents' home, never a real one). The Board shows one In progress card for it, marked live,
the summary counts "read live from active sessions", and its drawer starts with "Read live from the session on this
machine" and opens its lane in the Swarm. When the session ends the card leaves the Board. Dark at 1440 px, then
light at 390 px; after every step no console error, failed request or CSP violation, every control named, nothing
wider than the screen. Skipped when Chrome is not installed.
"""

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402
from swarm_fixture import claude_session  # noqa: E402

from kernel import agent_sessions  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
LIVE = "[...document.querySelectorAll('.ob-card')].find((e) => e.textContent.includes('Wire the payments form'))"


class BoardLiveUiTest(BoardUiCase):
    def session(self, minutes_ago):
        claude_session(self.agents, self.main, SID, started=self.now - dt.timedelta(hours=1),
                       last=dt.datetime.now(dt.UTC) - dt.timedelta(minutes=minutes_ago), title="Wire the payments form")
        agent_sessions.clear_cache()

    def test_FR_OBD1_AC_6_a_live_session_is_one_in_progress_card_and_leaves_when_it_ends_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.session(1)
        self.start()
        self.step("the live card, dark and wide")
        self.board()
        b.wait(f"!!{LIVE} && {LIVE}.classList.contains('col-in_progress') && {LIVE}.textContent.includes('live')",
               "the live card in In progress")
        self.assertIn("read live from active sessions", b.eval("document.querySelector('.ob-sum').textContent"))
        self.fits()
        self.step("its drawer opens its lane in the Swarm")
        b.eval(f"{LIVE}.click() || true")
        self.assertIn("Read live from the session on this machine", self.drawer_text())
        b.click('#td-drawer [data-key="td:ob-swarm"]', what="Open its lane in the Swarm")
        b.wait(f"location.hash.startsWith('#/p/{pid}/swarm')", "the Swarm")
        self.step("the session ended: the card leaves, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.session(45)
        self.board()
        self.assertFalse(b.eval(f"!!{LIVE}"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
