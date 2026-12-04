"""FR-OBD1-AC-5: one part's work on the organic board, with its counts per column, from the Board and Ask Rihma.

The stand-in project (tests/status_fakes.py) has its main source and a part "run 2" whose task manifest gives cards.
Everything is invented in a temp folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import ask_records_more, organic_board_part, project_scan  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class PartCase(bf.stand_in_case()):
    """The stand-in project (tests/board_fakes.py stand_in)."""


class PartTest(PartCase):
    def test_FR_OBD1_AC_5_the_board_narrowed_to_a_part_has_only_its_cards_and_their_counts(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        every = [c for c in project_scan.latest(self.p)["cards"] if str(c.get("part")).lower() == "run 2"]
        self.assertTrue(every)
        b = organic_board_part.for_part(self.p, "Run 2")                 # matched case-insensitively
        self.assertTrue(b["part_known"])
        self.assertTrue(all(c["part"] == "run 2" for c in b["cards"]))
        self.assertEqual(sum(b["counts"].values()), len(b["cards"]))
        self.assertIn(f"showing part Run 2: {len(b['cards'])} card(s)", b["part_said"])
        self.assertIn("run 2", b["parts"])
        self.assertIn("main", b["parts"])
        none = organic_board_part.for_part(self.p, "docs site")
        self.assertEqual((none["cards"], none["part_known"]), ([], False))
        self.assertIn("its parts are", none["part_said"])

    def test_FR_OBD1_AC_5_never_scanned_a_parts_counts_are_not_scanned_yet_never_zero(self):
        self.assertIsNone(organic_board_part.counts(self.p, "run 2"))
        self.assertIn("not scanned yet", organic_board_part.said(self.p, "run 2"))

    def test_FR_OBD1_AC_5_ask_rihma_about_a_part_gives_its_counts_and_takes_you_to_its_board(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        got = organic_board_part.counts(self.p, "run 2")
        out = ask_records_more.parts(self.factory, self.p, "developer", "what does the run part have?")
        self.assertIn(f"({got['total']} cards)", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/board?part=run%202")
        self.assertEqual(out["navigate"]["control"], "board_part")


class RouteTest(CockpitTestCase):
    def test_FR_OBD1_AC_5_the_board_route_takes_a_part(self):
        p = self.new(title="Bookings")
        bf.scan_doc(p, [bf.card(), bf.card("own-000000000002", "S1-2", "Remember the device", part="api"),
                        bf.card("own-000000000003", "S1-3", "Report export", part="api", column="done", status="done")],
                    number=1)
        status, b, _ = self.call("GET", f"/api/projects/{p.pid}/board/organic?part=API")
        self.assertEqual(status, 200, b)
        self.assertEqual(sorted(c["code"] for c in b["cards"]), ["S1-2", "S1-3"])
        self.assertEqual((b["counts"]["done"], b["counts"]["backlog"]), (1, 1))
        self.assertEqual(b["part_said"], "showing part API: 2 card(s)")
        status, every, _ = self.call("GET", f"/api/projects/{p.pid}/board/organic?by=part")
        self.assertEqual(sorted(g["key"] for g in every["groups"]), ["api", "main"])


if __name__ == "__main__":
    import unittest

    unittest.main()
