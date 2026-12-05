"""A Cursor lane on the Swarm carries its own open to-dos (CO-6, FR-SWM2-AC-15): the row of
kernel/agent_sessions.py reads the newest agent transcript of the workspace (kernel/cursor_work.py ``lane_todos``),
in Claude Code's shape, so the lane counts them, the idle lines name them and a nudge's prefill starts from the first.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import ConnectCase, cursor_transcript  # noqa: E402

from kernel import cursor_work, swarm, swarm_session_chat  # noqa: E402

CSID = "c0ffee00"


class CursorTodosOnTheSwarm(ConnectCase):
    def cursor_row(self) -> dict:
        rows = [s for s in self.fresh()["sessions"] if s["harness"] == "cursor"]
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def test_FR_SWM2_AC_15_a_cursor_row_has_its_open_todos_without_the_done_and_cancelled_ones(self):
        cursor_transcript(self.agent_home, self.main, CSID, [("1", "Wire the cart", "in_progress"),
                                                            ("2", "Write the cart tests", "pending"),
                                                            ("3", "Old idea", "cancelled"),
                                                            ("4", "Set up the repo", "completed")])
        row = self.cursor_row()
        self.assertEqual(row["todos"], [{"content": "Wire the cart", "status": "in_progress"},
                                        {"content": "Write the cart tests", "status": "pending"}])

    def test_FR_SWM2_AC_15_the_swarm_lane_counts_them_and_the_prefill_names_the_first_open_one(self):
        cursor_transcript(self.agent_home, self.main, CSID, [("1", "Wire the cart", "pending"),
                                                            ("2", "Write the cart tests", "pending")])
        row = self.cursor_row()
        v = swarm.view(self.p, "24h")
        lane = next(r for r in v["lanes"] if r.get("harness") == "cursor" and r.get("session"))
        self.assertEqual(lane["todos_open"], 2)
        self.assertIn("Wire the cart", swarm_session_chat.prefill(lane, row))

    def test_FR_SWM2_AC_15_a_workspace_with_no_transcripts_keeps_an_empty_list(self):
        self.assertEqual(cursor_work.lane_todos(None), [])
        self.assertEqual(cursor_work.lane_todos(self.tmp / "nowhere"), [])
        (self.agent_home / ".cursor" / "projects").mkdir(parents=True)
        self.assertEqual(self.fresh()["sessions"], [])


if __name__ == "__main__":
    import unittest

    unittest.main()
