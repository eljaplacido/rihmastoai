"""FR-STA1-AC-23, AC-24, AC-25 in a real browser (headless Chrome): live scan strip, readiness rows with readiness_fix
and hatched not-measured cells, Accept proposals sheet posting all ticked keys, and no inline style= attributes.
Skipped when Chrome is not installed."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase
from native_fixture import make_repo

from kernel.attach import attach


class ProjectStatusUiTest(BoardUiCase):
    scanned = False

    @classmethod
    def prepare(cls) -> None:
        repo = cls.tmp / "native-ui-repo"
        make_repo(repo)
        cls.project = attach(cls.factory, "Native Status UI", repo=repo, person="Dana Example", persona="developer")

    def test_FR_STA1_AC_24_readiness_and_accept_proposals_without_inline_styles(self) -> None:
        b = self.browser
        self.start()
        b.click("#person-chip", what="the person chip")
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")
        self.step("Readiness strip and Accept proposals sheet, dark and wide")
        self.overview()
        b.wait("document.querySelectorAll('[data-id=\"project_readiness\"] .rd-row').length === 6", "6 readiness rows")
        b.wait("!!document.querySelector('[data-control=\"readiness_fix\"]')", "readiness_fix button")
        b.wait("!!document.querySelector('[data-key=\"ps-scan-accept\"]')", "Accept proposals sheet")
        inline_styles = b.eval(
            "document.querySelectorAll('[data-id=\"project_readiness\"] [style], "
            "[data-key=\"ps-scan-accept\"] [style]').length"
        )
        self.assertEqual(inline_styles, 0)
        self.fits()
        self.step("Accept ticked proposals signed, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-key="ps-scan-accept-go"]', what="Accept proposals")
        self.toast("Mapped", "proposals accepted toast")
        self.assertEqual(len(self.project.ledger().of_kind("scan_accepted")), 1)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
