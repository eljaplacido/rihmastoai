"""FR-STA1-AC-15 in a real browser (headless Chrome): the criteria gap shows Copy a starter (modal with path and text)
and File it as a change (signed), then offers Hand it to a coding agent with the change id. Skipped without Chrome."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase


class ScanMissingUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        items = [{"code": f"M-{i}", "title": f"Open task {i}", "status": "todo"} for i in range(1, 5)]
        (cls.main / "backlog.json").write_text(json.dumps({"items": items}), encoding="utf-8")

    def test_FR_STA1_AC_15_copy_starter_and_file_change_handoff_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("Copy a starter modal on criteria gap, dark and wide")
        self.overview()
        b.wait("!!document.querySelector('[data-key=\"ps-miss-copy:criteria\"]')", "Copy a starter button")
        b.click('[data-key="ps-miss-copy:criteria"]', what="Copy a starter")
        b.wait("!!document.querySelector('#modal .mf-pre')", "starter modal")
        pre = b.eval("document.querySelector('#modal .mf-pre').textContent")
        self.assertIn("acceptance_criteria", pre)
        b.click('[data-key="ps-miss-copy-close"]', what="Close starter modal")
        self.fits()
        self.step("File it as a change and open hand-off dialog, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key="ps-miss-file:criteria"]', what="File it as a change")
        self.toast("Filed as change", "change filed toast")
        b.wait("!!document.querySelector('[data-key=\"ps-miss-hand:criteria\"]')", "Hand it to a coding agent button")
        b.click('[data-key="ps-miss-hand:criteria"]', what="Hand it to a coding agent")
        b.wait("!!document.querySelector('#ho-change')", "hand-off dialog")
        self.assertTrue(b.eval("document.querySelector('#ho-change').value.startsWith('C-')"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
