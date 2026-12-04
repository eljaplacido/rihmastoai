"""How much arrives each week on the Square (FR-SGA1): every report counted once in its week by where it came from,
open per week, the undated apart and the old ones not drawn; a week filters the signals; Ask Rihma says how much
arrives and whether it grows, and with nothing collected never says zero. The game of tests/signal_fixture.py with a
reports file of its own; skipped when git is not installed."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402
from signal_act_fixture import SquareBase  # noqa: E402

from kernel import assistant_chain, parity, signal_detect, signal_found, signal_view, signals_chat  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402

ROWS = [
    {"id": "a", "rev": 1, "summary": "The boat leaks", "area": "boats", "found_at": "2026-11-23", "found_by": "player",
     "status": "open"},
    {"id": "a", "rev": 2, "summary": "The boat leaks when full", "area": "boats", "found_at": "2026-11-23",
     "found_by": "player", "status": "fixed"},
    {"id": "b", "rev": 1, "summary": "The map is blank", "area": "map", "found_at": "2026-11-24", "found_by": "player",
     "status": "open"},
    {"id": "c", "rev": 1, "summary": "The mill has no door", "area": "map", "found_at": "2026-11-16",
     "found_by": "player", "status": "open"},
    {"id": "d", "rev": 1, "summary": "Fish swim on land", "area": "fishing", "found_at": "2026-11-10",
     "found_by": "player", "status": "fixed"},
    {"id": "e", "rev": 1, "summary": "Some sound is off", "area": "sound", "found_by": "player", "status": "open"},
    {"id": "f", "rev": 1, "summary": "An old crash", "area": "boats", "found_at": "2026-06-01", "found_by": "player",
     "status": "fixed"},
]


class VolumeTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        repo = self.tmp / "sig-repo-lakeside-village"
        (repo / "docs" / "evidence" / "reports.jsonl").write_text("\n".join(json.dumps(r) for r in ROWS) + "\n",
                                                                  encoding="utf-8")
        signal_fixture.git(repo, "add", "-A")
        signal_fixture.git(repo, "commit", "-q", "-m", "more reports", when="2026-11-23T09:00:00+00:00")
        signal_fixture.git(self.game.path("repo.git"), "fetch", "-q", str(repo), "+main:refs/remotes/upstream/main")
        signal_detect.clear()
        signal_found.forget()

    def test_FR_SGA1_AC_1_weekly_volume_counts_each_report_once_in_its_week(self):
        self.connect()
        v = signal_view.square(self.factory, self.game.pid)["volume"]
        weeks = v["weeks"]
        at = {w: i for i, w in enumerate(weeks)}
        self.assertEqual((weeks[-1], len(weeks)), ("2026-11-23", 12))
        testers = v["series"]["testers"]
        self.assertEqual([testers[at[w]] for w in ("2026-11-09", "2026-11-16", "2026-11-23")], [1, 1, 2])
        self.assertEqual([v["open"][at[w]] for w in ("2026-11-09", "2026-11-16", "2026-11-23")], [0, 1, 1])
        self.assertEqual(v["undated"], 1)
        self.assertEqual(sum(testers), 4)                     # the June one is older than 12 weeks: not drawn
        week = signal_view.square(self.factory, self.game.pid, {"week": "2026-11-16"})
        self.assertEqual([r["id"] for r in week["stream"]], ["c"])

    def test_FR_SGA1_AC_2_ask_rihma_says_how_much_arrives_and_the_trend(self):
        self.connect()
        out = signals_chat.answer(self.factory, "How much feedback arrives each week on Lakeside Village?", None,
                                  "product_owner")
        self.assertIn("2 signals (Testers and playtests 2), 1 of them still open", out["answer"])
        self.assertIn("11-09: 1, 11-16: 1, 11-23: 2", out["answer"])
        self.assertIn("It is growing", out["answer"])
        self.assertIn("1 more have no date", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/square?project={self.game.pid}&week=2026-11-23",
                                           "control": "square_volume"})
        chained = assistant_chain.first(self.factory, "is feedback growing?", self.game, "business_owner", None)
        self.assertEqual(chained["navigate"]["control"], "square_volume")

    def test_FR_SGA1_AC_2_with_nothing_collected_it_proposes_collecting_and_never_says_zero(self):
        out = signals_chat.answer(self.factory, "how many reports per week on Lakeside Village?", None,
                                  "product_owner")
        self.assertIn("Nothing is collected yet on Lakeside Village", out["answer"])
        self.assertNotRegex(out["answer"], r"\b0 (signals|reports|a week)\b")
        self.assertIn("connect_signal_source", [p["args"].get("op") for p in out["propose"]])

    def test_FR_SGA1_AC_1_the_volume_card_is_on_the_map_as_a_read(self):
        self.assertIn("square_volume", {c["id"] for c in ui_map()["controls"]})
        self.assertIn("square_volume", parity.READS)
        js = (Path(__file__).resolve().parent.parent / "cockpit" / "static" / "square_signals.js").read_text(
            encoding="utf-8")
        self.assertIn('"data-control": "square_volume"', js)


if __name__ == "__main__":
    unittest.main()
