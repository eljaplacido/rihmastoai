"""FR-OBD1-AC-7 in a real browser (headless Chrome over the DevTools protocol): a scan's delivery documents.

The stand-in project (tests/board_ui_base.py) with a RUNBOOK and an ARCHITECTURE document, scanned. The Project
status card's "Its own way of working" has the chip "Delivery documents: n"; its drawer lists each document with its
folder and path and an Ask Rihma button; "Where it is delivered" lists them beside the deploy targets. Dark at 1440
px, then light at 390 px; after every step no console error, failed request or CSP violation, every control named,
nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
from board_ui_base import BoardUiCase  # noqa: E402

CHIP = "document.querySelector('[data-key=\"ps-st:docs\"]')"


class ScanDeliveryUiTest(BoardUiCase):
    @classmethod
    def prepare(cls):
        sf.write(cls.main, {"docs/RUNBOOK.md": "# Runbook\n", "ARCHITECTURE.md": "# Architecture\n"})
        sf.git(cls.main, "add", "-A")
        sf.git(cls.main, *sf.GIT_ID, "commit", "-q", "-m", "docs")

    def test_FR_OBD1_AC_7_the_delivery_documents_with_their_source_dark_light_wide_narrow(self):
        b = self.browser
        self.start()
        self.step("the chip and its drawer, dark and wide")
        self.overview()
        b.wait(f"!!{CHIP}", "the delivery documents' chip")
        self.assertIn("Delivery documents: 3", b.eval(f"{CHIP}.textContent"))
        b.click('[data-key="ps-st:docs"]', what="Delivery documents")
        drawer = self.drawer_text()
        for words in ("main: docs/RUNBOOK.md", "main: ARCHITECTURE.md", "main: README.md"):
            self.assertIn(words, drawer)
        b.wait("!!document.querySelector('#td-drawer [data-key=\"td:ps-doc:runbook\"]')", "Ask Rihma about the runbook")
        self.close_drawer()
        self.fits()
        self.step("Where it is delivered, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.overview()
        b.wait("!!document.querySelector('.ps-docs [data-doc=\"runbook\"]')", "the runbook beside the deploy targets")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
