"""FR-STA1-AC-17 in a real browser (headless Chrome): the Since yesterday strip, window toggle to This week, drill
drawer and card badges on the Board, dark at 1440 px and light at 390 px. Skipped when Chrome is not installed."""

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase

from kernel import project_scan
from kernel.store import FixedClock


class BoardSinceUiTest(BoardUiCase):
    scanned = False

    @classmethod
    def prepare(cls) -> None:
        earlier = (cls.now - dt.timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cls.factory.clock = FixedClock(earlier)
        (cls.main / "backlog.json").write_text(json.dumps({
            "items": [{"code": "S1-1", "title": "Initial step", "status": "todo"}],
        }), encoding="utf-8")
        project_scan.scan(cls.project, home=cls.home, person="Dana Example", persona="developer")
        cls.factory.clock = FixedClock(cls.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        (cls.main / "backlog.json").write_text(json.dumps({
            "items": [
                {"code": "S1-1", "title": "Initial step", "status": "doing"},
                {"code": "S1-2", "title": "Brand new card", "status": "todo"},
            ],
        }), encoding="utf-8")
        project_scan.scan(cls.project, home=cls.home, person="Dana Example", persona="developer")

    def test_FR_STA1_AC_17_since_yesterday_strip_drawer_and_toggle_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("Since yesterday chips and card badges, dark and wide")
        self.board()
        b.wait("!!document.querySelector('[data-key=\"ob-since:new\"]')", "new cards chip")
        b.wait("!!document.querySelector('[data-since-badge=\"new\"]')", "new card badge")
        b.click('[data-key="ob-since:new"]', what="open new cards drawer")
        drawer = self.drawer_text()
        self.assertIn("Brand new card", drawer)
        self.close_drawer()
        self.fits()
        self.step("toggle to This week, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key="ob-since-window"]', what="switch window to This week")
        b.wait("document.querySelector('[data-key=\"ob-since-window\"]').textContent.includes('This week')", "This week")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
