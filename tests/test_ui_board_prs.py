"""FR-STA1-AC-21 in a real browser (headless Chrome): pull request chips linked by item code on Board cards and listed
in the card drawer, dark at 1440 px and light at 390 px. Skipped when Chrome is not installed."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase

from kernel import pr_links


class BoardPrsUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        (cls.main / "backlog.json").write_text(json.dumps({
            "items": [{"code": "S1-22", "title": "Rotate signing key", "status": "review"}],
        }), encoding="utf-8")
        pr_patch = mock.patch.object(pr_links, "read", return_value={
            "measured": True, "why": None, "count": 1,
            "prs": [{"number": 42, "title": "S1-22 rotate signing key", "state": "open", "branch": "s1-22-rotate",
                     "url": "https://github.com/example-org/bookings/pull/42", "codes": ["S1-22"]}],
        })
        pr_patch.start()
        cls.patches.append(pr_patch)

    def test_FR_STA1_AC_21_pr_chips_and_drawer_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("PR chip on card and in drawer, dark and wide")
        self.board()
        b.wait("!!document.querySelector('[data-key=\"ob-pr:42\"]')", "PR #42 chip")
        chip_txt = b.eval("document.querySelector('[data-key=\"ob-pr:42\"]').textContent")
        self.assertIn("#42", chip_txt)
        self.fits()
        self.step("PR listed inside card drawer, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.assertTrue(b.eval("document.querySelector('.ob-card a') === null"))
        b.click('.ob-card', text="Rotate signing key", what="open card with linked PR")
        drawer = self.drawer_text()
        self.assertIn("PR #42", drawer)
        self.assertTrue(b.eval("!!document.querySelector('#td-drawer a[href=\"https://github.com/example-org/bookings/pull/42\"]')"))
        self.close_drawer()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
