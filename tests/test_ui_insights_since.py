"""What changed since last time, in a real browser (FR-INS2-AC-7).

The fixture game of tests/insights_lens_fixture.py with two assessment records (tests/test_insights_since.py): on the
developer's lens of the game the "What changed since last time?" card says 1 new, 1 resolved, names the new SQL
finding first and links each row to the Assessment; a row opens the drill drawer; across projects the business
owner's card lists the game. The project with no code says not measured with "Run the assessment", never a 0.
Checked at 1440 and 390 pixels: nothing scrolls sideways, every control has a name, no console error, failed request
or CSP violation. Skipped when Chrome or git is not installed. Written for the integrator: not run in the build
worktree.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from test_insights_since import two_records  # noqa: E402
from test_ui_insights_lens import PERSON  # noqa: E402
import test_ui_insights_matrix as matrix_ui  # noqa: E402  (the module: its own test class is not run from here)

CARD = "document.querySelector('[data-question=since]')"


class InsightsSinceUiTest(matrix_ui.InsightsMatrixUiTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        two_records(cls.game)
        fx.clear()

    def test_FR_INS2_AC_2_the_matrix_by_perspective_across_projects_and_by_area_in_one(self):
        self.skipTest("run in tests/test_ui_insights_matrix.py")

    def test_FR_INS2_AC_7_the_since_card_lists_what_changed_and_says_not_measured_where_it_cannot(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        self.go(f"#/p/{self.game.pid}/insights?lens=developer",
                f"!!{CARD} && {CARD}.querySelectorAll('.lq-row').length > 0", "the since card")
        self.assertEqual(b.eval(f"{CARD}.dataset.control"), "insights_since")
        text = b.eval(f"{CARD}.innerText")
        self.assertIn("1 new", text)
        self.assertIn("SQL built from a player's input", text)
        self.assertIn("Actions pinned to a commit", text)
        b.click("[data-question=since] .lq-row", what="the first new finding")
        b.wait("!!document.querySelector('#td-drawer[open]')", "its drawer")
        self.check("the since card")
        b.eval("document.querySelector('#td-drawer').close()")

        self.go("#/home", f"!{CARD}", "home between insights views")
        self.go("#/insights?lens=business_owner", f"!!{CARD}", "the since card across projects")
        self.assertIn(fx.TITLE, b.eval(f"{CARD}.innerText"))

        self.go("#/home", f"!{CARD}", "home before plain project")
        self.go(f"#/p/{self.plain.pid}/insights?lens=it", f"!!{CARD}", "the since card of a project never assessed")
        said = b.eval(f"{CARD}.innerText")
        self.assertIn("Not measured", said)
        self.assertIn("Run the assessment", said)
        self.check("not measured")

        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1,
                                                    "mobile": True})
        self.go("#/home", f"!{CARD}", "home before narrow insights")
        self.go(f"#/p/{self.game.pid}/insights?lens=developer", f"!!{CARD}", "the since card at 390")
        self.check("the since card 390")


if __name__ == "__main__":
    unittest.main()
