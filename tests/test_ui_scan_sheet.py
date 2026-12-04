"""FR-OBD1-AC-3 in a real browser (headless Chrome over the DevTools protocol): what the scan proposes, decided.

The stand-in project (tests/board_ui_base.py), never scanned. Scan this project on the Board opens the sheet of what
it proposes, grouped by the file or session each card came from; Not this on one card and Not this source on another
source take them off the Board, signed; the chip "N proposed by the scan" reopens the sheet; Restore brings the
source back; Accept all empties it. Dark at 1440 px, then light at 390 px; after every step no console error, failed
request or CSP violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402

from kernel import project_scan  # noqa: E402


class ScanSheetUiTest(BoardUiCase):
    scanned = False

    def test_FR_OBD1_AC_3_the_sheet_after_a_scan_accepts_and_dismisses_by_card_and_source_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.start()
        self.step("never scanned: Scan this project on the Board")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/board"})
        b.wait("!!document.querySelector('[data-key=\"ob:scan\"]')", "Scan this project")
        b.click('[data-key="ob:scan"]', what="Scan this project")
        self.toast("Scanned", "the scan said")
        b.wait("!!document.querySelector('#td-drawer[open] [data-id=\"scan_sheet\"]')", "the sheet of what it proposes")
        sheet = b.eval("document.querySelector('#td-drawer').textContent")
        self.assertIn("TASKS.md", sheet)
        self.assertIn("Not this source", sheet)
        self.fits()
        self.step("Not this on one card")
        cards = project_scan.latest(self.project)["cards"]
        guide = next(c for c in cards if c["title"] == "Write the onboarding guide")
        b.type(f"#ss-why-{guide['id']}", "an old plan")
        b.click(f'#td-drawer [data-key="ss-not:{guide["id"]}"]', what="Not this")
        self.toast("dismissed 1", "the decision said")
        self.assertEqual(len(self.project.ledger().of_kind("scan_proposals_decided")), 1)
        self.board()
        self.assertFalse(b.eval(f"!!document.querySelector('[data-card=\"{guide['id']}\"]')"))
        self.step("the chip reopens the sheet; Not this source")
        b.click('[data-key="ob-proposed"]', what="N proposed by the scan")
        b.wait("!!document.querySelector('#td-drawer[open] [data-id=\"scan_sheet\"]')", "the sheet")
        b.click('#td-drawer [data-key="ss-not-source:TASKS.md"]', what="Not this source")
        self.toast("dismissed", "the decision said")
        self.step("Restore the source, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key="ob-proposed"]', what="N proposed by the scan")
        b.wait("!!document.querySelector('#td-drawer [data-key=\"ss-restore:TASKS.md\"]')", "Restore the source")
        b.click('#td-drawer [data-key="ss-restore:TASKS.md"]', what="Restore")
        self.toast("brought back as proposals", "the restore said")
        self.step("Accept all")
        b.click('[data-key="ob-proposed"]', what="N proposed by the scan")
        b.wait("!!document.querySelector('#td-drawer [data-key=\"td:ss-accept-all\"]')", "Accept all")
        b.click('#td-drawer [data-key="td:ss-accept-all"]', what="Accept all")
        self.toast("Accepted", "the decision said")
        b.wait("!document.querySelector('[data-key=\"ob-proposed\"]')", "nothing proposed any more")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
