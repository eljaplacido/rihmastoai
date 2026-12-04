"""FR-STA2: the board variant and the discipline board over the cockpit's routes (cockpit/board_variant_routes.py).

Reads need no approval; the platform default and a project's own variant are signed by a person as a product owner,
developer or IT, and refused for anyone else, changing nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import CockpitTestCase  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class VariantRouteTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        self.base = f"/api/projects/{self.p.pid}/board"

    def test_FR_STA2_AC_1_the_routes_read_and_set_the_variant_for_every_project_or_this_one(self):
        status, got, _ = self.call("GET", "/api/board/variant")
        self.assertEqual((status, got["variant"], got["scope"]), (200, "standard", "platform"))
        self.assertIn("game_studio", got["presets"])
        status, got, _ = self.call("PUT", "/api/board/variant", {"variant": "disciplines", "preset": "product_team",
                                                                 **DANA})
        self.assertEqual((status, got["platform"]["preset"]), (200, "product_team"), got)
        status, got, _ = self.call("GET", f"{self.base}/variant")
        self.assertEqual((got["variant"], got["scope_said"]), ("disciplines", "Every project (platform default)"))
        status, got, _ = self.call("PUT", f"{self.base}/variant", {"variant": "disciplines", "preset": "game_studio",
                                                                   **DANA})
        self.assertEqual((status, got["preset"], got["scope"]), (200, "game_studio", "project"), got)
        status, got, _ = self.call("PUT", f"{self.base}/variant", {"inherit": True, **DANA})
        self.assertEqual((status, got["scope"], got["preset"]), (200, "platform", "product_team"))

    def test_FR_STA2_AC_1_no_person_or_a_persona_that_does_not_set_it_is_refused_and_nothing_changes(self):
        for body in ({"variant": "disciplines", "person": "", "persona": "developer"},
                     {"variant": "disciplines", "person": "Bo Owner", "persona": "business_owner"}):
            status, out, _ = self.call("PUT", f"{self.base}/variant", body)
            self.assertEqual(status, 403, out)
            status, out, _ = self.call("PUT", "/api/board/variant", body)
            self.assertEqual(status, 403, out)
        self.assertEqual(self.call("GET", f"{self.base}/variant")[1]["variant"], "standard")
        status, out, _ = self.call("PUT", f"{self.base}/variant", {"variant": "sideways", **DANA})
        self.assertEqual(status, 400, out)

    def test_FR_STA2_AC_2_the_discipline_board_says_when_it_does_not_apply_and_reads_once_switched(self):
        status, got, _ = self.call("GET", f"{self.base}/disciplines")
        self.assertEqual((status, got["applies"], got["next"]), (200, False, "variant"))
        self.call("PUT", f"{self.base}/variant", {"variant": "disciplines", "preset": "game_studio", **DANA})
        status, got, _ = self.call("GET", f"{self.base}/disciplines")
        self.assertEqual((status, got["applies"], got["scanned"], got["next"]), (200, True, False, "scan"))
        self.assertEqual({b["state"] for b in got["heartbeats"]}, {"not_measured"})
        status, got, _ = self.call("GET", f"{self.base}/disciplines?persona=product_owner&person=Pia+Product")
        self.assertEqual((status, got["needs_view"]["focus"]), (200, "late"))


if __name__ == "__main__":
    import unittest

    unittest.main()
