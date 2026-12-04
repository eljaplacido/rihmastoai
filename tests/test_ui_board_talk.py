"""FR-STA1-AC-16, AC-22 in a real browser (headless Chrome): Questions waiting grouped by whom and Updates feed on the
Board, each opening the drill drawer, dark at 1440 px and light at 390 px. Skipped when Chrome is not installed."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase


class BoardTalkUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        (cls.main / "QUESTIONS.md").write_text(
            "| ID | Question | Waiting on | Asked |\n"
            "|---|---|---|---|\n"
            "| Q-1 | Which region hosts the queue? | Dana Example | 2026-12-01 |\n"
            "| Q-2 | Does the worker retry timeouts? | Claude Code | 2026-12-02 |\n",
            encoding="utf-8",
        )
        (cls.main / "UPDATES.md").write_text(
            "# Updates\n\n## 2026-12-02\n- Shipped the retry policy (Mira)\n",
            encoding="utf-8",
        )

    def test_FR_STA1_AC_16_questions_and_updates_on_board_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("Board shows grouped questions and updates feed, dark and wide")
        self.board()
        b.wait("!!document.querySelector('[data-id=\"board_talk\"]')", "questions and updates block")
        said = b.eval("document.querySelector('[data-id=\"board_talk\"]').textContent")
        self.assertIn("Questions waiting", said)
        self.assertIn("Which region hosts the queue?", said)
        self.assertIn("Shipped the retry policy", said)
        b.click('[data-key^="bq:q:"]', what="open a waiting question")
        drawer = self.drawer_text()
        self.assertIn("QUESTIONS.md", drawer)
        self.close_drawer()
        self.fits()
        self.step("Updates drawer, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key^="bu:u:"]', what="open an update")
        upd = self.drawer_text()
        self.assertIn("UPDATES.md", upd)
        self.close_drawer()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
