"""FR-XBD1 in a real browser (headless Chrome over the DevTools protocol): a board kept outside git kept in step.

The scanned stand-in project (tests/board_ui_base.py). The Board's External board panel says no board is linked;
Link it takes a board only a coding agent reaches (no network: the agent is played by the test, as
rihma_board_report records it). Once the agent has reported the board, the panel says how many differ, lists the
changes ticked for push, and Review the changes and push asks for one signed confirmation listing each; the changes
go to the agent's outbox, the job's progress shows, and the panel says what waits. An item only on the board is
ignored. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. Skipped when Chrome is not installed. Written for the integrator
to run.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import external_board_agent  # noqa: E402

ADDRESS = "https://boards.example.com/bookings/board-1"
REPORTED = [{"id": "201", "code": "S1-2", "title": "Remember the device", "status": "todo"},
            {"id": "202", "title": "Only on the team board", "status": "todo"}]


class BoardSyncUiTest(BoardUiCase):
    def test_FR_XBD1_AC_6_link_report_and_push_to_the_agents_outbox_dark_light_wide_narrow(self):
        b = self.browser
        self.start()
        self.step("the External board panel says nothing is linked")
        self.board()
        b.wait("!!document.querySelector('.xb-board [data-key=\"xb-link-empty\"]')", "the panel's Link it")
        self.assertIn("not measured", b.eval("document.querySelector('[data-key=\"xb-state\"]').textContent"))
        self.step("link a board only the agent reaches")
        b.click('[data-key="xb-link-empty"]', what="Link it")
        self.choose('[data-key="xb-link:kind"]', "agent")
        b.type('[data-key="xb-link:address"]', ADDRESS)
        b.click('[data-key="xb-link:save"]', what="Save the link")
        self.toast("The board is linked for this project.", "the link said")
        self.assertEqual(self.project.ledger().of_kind("board_linked")[-1]["event"]["payload"]["kind"], "agent")
        self.step("the agent reports the board; the panel shows what differs")
        external_board_agent.report(self.project, json.dumps(REPORTED), [], agent="claude-code", person=PERSON,
                                    persona="developer")
        self.board()
        b.wait("!!document.querySelector('[data-key=\"xb-preview\"] .xb-delta')", "the changes to keep it in step")
        self.assertIn("difference", b.eval("document.querySelector('[data-key=\"xb-state\"]').textContent"))
        self.assertTrue(b.eval("!!document.querySelector('.xb-delta.k-push input:checked')"))
        self.step("ignore the item only on the board")
        b.click('[data-key^="xb-keep:ignore:"]', what="Ignore")
        self.toast("Ignore", "the ignore said")
        self.step("review and push, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key="xb-push"]', what="Review the changes and push")
        b.wait("!!document.querySelector('.xb-confirm li')", "the confirmation listing each change")
        b.click('[data-key="xb-push:confirm"]', what="Push the changes")
        self.toast("Pushing", "the push said")
        b.wait("(document.querySelector('.xb-board') || {}).textContent.includes(\"waiting in the agent's outbox\")",
               "the outbox said")
        self.assertTrue(external_board_agent.outbox(self.project)["queued"])
        self.assertTrue(self.project.ledger().of_kind("board_sync_queued"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
