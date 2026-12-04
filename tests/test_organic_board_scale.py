"""FR-OBD1-AC-4: the organic board holds a project of thousands of cards over dozens of parts.

A scan of 3,500 invented cards across 40 parts is kept (more than the Board's cap of 3,000): the Board says how many it
shows of how many found, its counts add up, its swimlanes come in order and it is served within the time a page waits.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import board_more_cards, organic_board, project_scan  # noqa: E402
from kernel.work_structures import COLUMNS  # noqa: E402

N = 3500
PARTS = 40
COLS = list(COLUMNS)


def many() -> list[dict[str, object]]:
    out = []
    for i in range(N):
        col = COLS[i % len(COLS)]
        out.append(bf.card(f"own-{i:012x}", f"S{i // 100}-{i % 100}", f"Card number {i}", col,
                           {"backlog": "todo", "in_progress": "doing"}.get(col, col), part=f"part-{i % PARTS:02d}",
                           owner=f"owner-{i % 7}"))
    return out


class ScaleTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        board_more_cards.clear_cache()
        self.p = self.new(title="Large")
        bf.scan_doc(self.p, many(), number=1, cards_found=N)
        self.enterContext(mock.patch("kernel.fixes_hub.suggest", return_value=[]))

    def test_FR_OBD1_AC_4_a_board_over_the_cap_says_how_many_it_shows_of_how_many_found(self):
        b = organic_board.board(self.p, "part")
        own = [c for c in b["cards"] if c["source"]["kind"] == "own"]
        self.assertEqual(len(own), project_scan.MAX_CARDS)
        self.assertTrue(b["capped"])
        self.assertEqual((b["total_found"], b["total_at_least"]), (N, False))
        self.assertEqual(b["limits"]["max_cards"], project_scan.MAX_CARDS)
        self.assertEqual(set(b["limits"]), {"cell", "more", "compact_over", "fold_done_over", "max_cards"})

    def test_FR_OBD1_AC_4_counts_add_up_and_lanes_come_in_order(self):
        b = organic_board.board(self.p, "part")
        self.assertEqual(sum(b["counts"].values()), len(b["cards"]))
        self.assertEqual(len(b["groups"]), PARTS)
        for g in b["groups"]:
            self.assertEqual(sum(g["counts"].values()), g["total"])
        self.assertEqual(sum(g["total"] for g in b["groups"]), len(b["cards"]))
        open_ = [g["total"] - g["counts"]["done"] for g in b["groups"]]
        self.assertEqual(open_, sorted(open_, reverse=True))                 # the busiest lane first
        owners = organic_board.board(self.p, "owner")
        self.assertEqual(len(owners["groups"]), 7)

    def test_FR_OBD1_AC_4_the_board_is_served_within_a_second_and_a_half(self):
        organic_board.board(self.p, "part")                                    # the first read warms the caches
        start = time.perf_counter()
        organic_board.board(self.p, "part")
        self.assertLess(time.perf_counter() - start, 1.5)


class RealScanTest(bf.stand_in_case()):
    """A real scan of work lists longer than the Board's cap keeps the count it found before the cut (each folder
    keeps at most work_structures.MAX_ITEMS, so the work is spread over the main folder and three parts)."""

    def test_FR_OBD1_AC_4_a_real_scan_over_the_cap_says_the_real_total(self):
        from kernel.work_structures import MAX_ITEMS

        each = (project_scan.MAX_CARDS + 400) // 4
        found = each * 4
        self.assertLessEqual(each, MAX_ITEMS)
        folders = [self.main] + [self.main.parent / f"part-{n}" for n in range(3)]
        for n, folder in enumerate(folders):
            folder.mkdir(parents=True, exist_ok=True)
            rows = "".join(f"- [ ] Piece of work {n}-{i}\n" for i in range(each))
            (folder / "TASKS.md").write_text("# Tasks\n\n" + rows, encoding="utf-8")
        self.p.write("parts.json", [{"path": str(f), "label": f.name, "kind": "folder"} for f in folders[1:]])
        project_scan.scan(self.p, home=self.home, person="Dana Example", persona="developer")
        doc = project_scan.latest(self.p)
        self.assertEqual(len(doc["cards"]), project_scan.MAX_CARDS)
        self.assertGreaterEqual(doc["cards_found"], found)
        with mock.patch("kernel.fixes_hub.suggest", return_value=[]):
            b = organic_board.board(self.p, "part")
        self.assertTrue(b["capped"])
        self.assertEqual((b["total_found"], b["total_at_least"]), (doc["cards_found"], False))

    def test_FR_OBD1_AC_4_an_earlier_scan_cut_at_the_cap_says_at_least(self):
        cards = many()[:project_scan.MAX_CARDS]
        bf.scan_doc(self.p, cards, number=1)                                     # kept before cards_found was said
        with mock.patch("kernel.fixes_hub.suggest", return_value=[]):
            b = organic_board.board(self.p, "part")
        self.assertTrue(b["capped"])
        self.assertEqual((b["total_found"], b["total_at_least"]), (project_scan.MAX_CARDS, True))
        small = bf.scan_doc(self.p, cards[:20], number=2)
        self.assertNotIn("cards_found", small)
        with mock.patch("kernel.fixes_hub.suggest", return_value=[]):
            b = organic_board.board(self.p, "part")
        self.assertEqual((b["capped"], b["total_found"], b["total_at_least"]), (False, 20, False))


if __name__ == "__main__":
    import unittest

    unittest.main()
