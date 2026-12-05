"""FR-STA1-AC-18 in a real browser (headless Chrome over the DevTools protocol): the board kept outside git, read.

The scanned stand-in project (tests/board_ui_base.py), whose skill names a board kept outside git. The Project status
card's External board opens a drawer with the board's data model and the words that the board is the status master;
Import its export takes a pasted JSON export, and its items stand on the Board as cards with their own status words.
Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation, every
control named, nothing wider than the screen. Skipped when Chrome is not installed. Written for the integrator to run.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402

EXPORT = [{"id": "301", "code": "S1-9", "title": "Weekly digest e-mail", "status": "doing"},
          {"id": "302", "title": "Archive old bookings", "status": "parked"}]
BOARD_SKILL = """---
name: backlog-sync
---
# Backlog sync

The team's board lives at https://claude.ai/code/artifact/0000-board-example and is the status master.

| collection | fields |
|---|---|
| epics | id, title, stage, owner |
| items | code, title, status, owner |

- items status: refine | todo | doing | review | done
- Epic stages: need -> defined -> delivery -> delivered
"""


class ExternalBoardUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        (cls.main / ".claude" / "skills" / "backlog-sync" / "SKILL.md").write_text(BOARD_SKILL, encoding="utf-8")

    def test_FR_STA1_AC_18_the_boards_model_is_shown_and_its_export_becomes_cards_dark_light_wide_narrow(self):
        b = self.browser
        self.start()
        self.step("the status card's External board opens its drawer")
        self.overview()
        b.wait("!!document.querySelector('[data-key=\"ps-st:boards\"]')", "the External board on the status card")
        b.click('[data-key="ps-st:boards"]', what="External board")
        text = self.drawer_text()
        self.assertIn("status master", text)
        self.assertIn("epics", text)
        self.step("import its export, pasted")
        b.click('#td-drawer [data-key="td:extboard-import"]', what="Import its export")
        b.type('[data-key="extboard:text"]', json.dumps(EXPORT))
        b.click('[data-key="extboard:import"]', what="Import")
        self.toast("Imported 2 items", "the import said")
        self.assertEqual(self.project.ledger().of_kind("external_board_imported")[-1]["event"]["payload"]["count"], 2)
        self.step("the items are cards on the Board, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.board()
        b.wait("[...document.querySelectorAll('.ob-card')].some((c) => c.textContent.includes('Weekly digest'))",
               "the imported item on the Board")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
