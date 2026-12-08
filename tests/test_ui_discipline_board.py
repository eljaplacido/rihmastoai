"""FR-STA2 in a real browser (headless Chrome over the DevTools protocol): the Board as one board per discipline.

The scanned stand-in project (tests/board_ui_base.py), with two disciplines of its own mapped by their owners' words
(Sign-in: Mira, Reports: Olli) and a NEEDS.md with a late need of Reports on Sign-in. As a product owner the Board's
"Board variant" control switches the project to disciplines (this project only); the discipline boards show a lane
per discipline with counts per column, the late need first (its drawer names NEEDS.md), a heartbeat per discipline
(or "no heartbeat read") and the handbook gaps with how to add one. Switching back to Standard hides them. Dark at
1440 px, then light at 390 px; after every step no console error, failed request or CSP violation, every control
named, nothing wider than the screen. Skipped when Chrome is not installed. Written for the integrator to run.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import board_variants  # noqa: E402

OWN = [{"label": "Sign-in", "folders": ["auth"], "words": ["mira"]},
       {"label": "Reports", "folders": ["reports"], "words": ["olli"]}]
NEEDS_MD = "# Needs\n\n- [ ] Reports needs the device token from Sign-in by 2026-01-05 (since 2025-12-20)\n"


class DisciplineBoardUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        (cls.main / "NEEDS.md").write_text(NEEDS_MD, encoding="utf-8")
        (cls.main / "auth").mkdir(exist_ok=True)
        (cls.main / "auth" / "HANDBOOK.md").write_text("# Sign-in handbook\n", encoding="utf-8")

    def as_product_owner(self) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.click('label[for="pp-product_owner"]', what="the product owner persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def test_FR_STA2_AC_2_the_board_switches_to_discipline_boards_with_needs_heartbeats_and_handbooks(self):
        b = self.browser
        self.start()
        self.as_product_owner()
        self.step("the Board variant control says Standard, every project")
        self.board()
        b.wait("!!document.querySelector('[data-key=\"board-variant\"]')", "the Board variant control")
        self.assertIn("Standard", b.eval("document.querySelector('[data-key=\"board-variant\"]').textContent"))
        # the panel is drawn first and takes itself away once the server says the standard Board applies
        b.wait("!document.querySelector('.db-board')", "no discipline boards on the standard Board")
        self.step("switch this project to its own disciplines")
        b.click('[data-key="board-variant"]', what="Board variant")
        b.click('[data-key="dv:variant:disciplines"]', what="Disciplines")
        self.choose('[data-key="dv:preset"]', "custom")
        b.type('[data-key="dv:custom"]', "\n".join(d["label"] + ": " + ", ".join(d["folders"]) for d in OWN))
        b.click('[data-key="dv:save"]', what="Save")
        self.toast("Board variant: disciplines (This project only)", "the variant said")
        self.assertEqual(self.project.ledger().of_kind("board_variant_set")[-1]["event"]["payload"]["scope"],
                         "project")
        # the owners' words are a project's own mapping: set them as the dialog's API would
        board_variants.set_variant(self.factory, self.project, {"variant": "disciplines", "preset": "custom",
                                                                "disciplines": OWN},
                                   person=PERSON, persona="product_owner")
        self.board()
        b.wait("!!document.querySelector('.db-board .db-lane')", "the discipline boards")
        lanes = b.eval("[...document.querySelectorAll('.db-lane')].map((l) => l.dataset.discipline)")
        self.assertIn("sign_in", lanes)
        self.assertIn("reports", lanes)
        self.step("the late need first, its drawer names where it is written")
        b.wait("!!document.querySelector('[data-key=\"db-need:0\"]')", "the needs between disciplines")
        self.assertIn("late", b.eval("document.querySelector('[data-key=\"db-need:0\"]').textContent"))
        b.click('[data-key="db-need:0"]', what="the late need")
        self.assertIn("NEEDS.md", self.drawer_text())
        self.close_drawer()
        self.step("heartbeats and handbooks, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        beats = b.eval("document.querySelector('[data-key=\"db-beats\"]').textContent")
        self.assertNotIn(": 0", beats)
        b.click('[data-key="db-book:sign_in"]', what="the Sign-in handbook")
        self.assertIn("auth/HANDBOOK.md", self.drawer_text())
        self.close_drawer()
        b.click('[data-key="db-book-how:reports"]', what="How to add the Reports handbook")
        self.assertIn("HANDBOOK.md", self.drawer_text())
        self.close_drawer()
        self.fits()
        self.step("back to the standard Board")
        b.click('[data-key="board-variant"]', what="Board variant")
        b.click('[data-key="dv:inherit"]', what="Use the platform default here")
        self.toast("Board variant: standard", "the variant said")
        self.board()
        b.wait("!document.querySelector('.db-board')", "no discipline boards")
        self.check()


if __name__ == "__main__":
    unittest.main()
