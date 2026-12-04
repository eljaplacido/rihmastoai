"""FR-STA1-AC-19 in a real browser (headless Chrome): priority and size chips on cards, Group by priority, and epic
swimlane headers with title, stage and owner, dark at 1440 px and light at 390 px. Skipped without Chrome."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase


class BoardPriorityUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        doc = {
            "epics": [{"id": "E-1", "title": "Account login", "stage": "building", "owner": "Mira"}],
            "items": [
                {"code": "P-1", "title": "One-time code sign-in", "status": "doing", "priority": "must",
                 "size": "M", "epic": "E-1", "owner": "Mira"},
                {"code": "P-2", "title": "Remember trusted browser", "status": "todo", "priority": "could",
                 "size": "S", "epic": "E-1"},
            ],
        }
        (cls.main / "backlog.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")

    def test_FR_STA1_AC_19_priority_size_and_epic_headers_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("priority and size chips, Group by priority, dark and wide")
        self.board()
        b.wait("!!document.querySelector('[data-priority=\"must\"]')", "priority chip")
        b.wait("!!document.querySelector('[data-size=\"M\"]')", "size chip")
        self.choose('[data-control="board_group"]', "priority")
        b.wait("!!document.querySelector('.ob-lane[data-group=\"must\"]')", "must priority lane")
        self.fits()
        self.step("epic swimlane header and card drawer, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.choose('[data-control="board_group"]', "epic")
        b.wait("!!document.querySelector('[data-epic-meta=\"E-1\"]')", "epic metadata in lane header")
        meta = b.eval("document.querySelector('[data-epic-meta=\"E-1\"]').textContent")
        self.assertIn("Account login", meta)
        self.assertIn("building", meta)
        b.click('.ob-lane[data-group="E-1"] .ob-card', what="open priority card")
        drawer = self.drawer_text()
        self.assertIn("Priority:", drawer)
        self.assertIn("Size:", drawer)
        self.close_drawer()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
