"""A timed cold start (FR-PRF1-AC-12): tools/cold_load.py copies a home, lets the cockpit measure and keep its answers
once, restarts it with the snapshot only, and times the scorecard, Context health, the Data page and a context map
twice per persona; the original home is never written, the restart reads the kept answers back, a route that fails
reads "not measured", and a first read over the budget fails the run."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import cold_load  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from signal_tools_base import snapshot  # noqa: E402


class ColdLoadTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.new(title="Equipment loans")
        self.new(title="Ferry timetable")
        self.out = Path(tempfile.mkdtemp(dir=self.tmp, prefix="out-"))

    def test_FR_PRF1_AC_12_a_cold_start_is_timed_on_a_copy_and_reads_the_kept_answers_back(self) -> None:
        home = Path(self.factory.home)
        before = snapshot(home)
        report = cold_load.run(home, self.out, budget=60.0, personas=("developer", "it"))
        self.assertEqual(snapshot(home), before)                               # the original is only read
        self.assertGreater(report["first_life"]["kept"], 0)
        self.assertGreater(report["restart"]["loaded"], 0)                     # served from kept.json after restart
        rows = report["restart"]["rows"]
        self.assertEqual({r["route"] for r in rows}, {"scorecard", "context health", "data", "context map"})
        self.assertEqual({r["persona"] for r in rows}, {"developer", "it"})
        for r in rows:
            for read in (r["first"], r["second"]):
                self.assertTrue(isinstance(read["seconds"], float) or read["seconds"] == "not measured", r)
        self.assertEqual(report["over"], [])
        saved = json.loads((self.out / "cold-load.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["budget"], 60.0)
        self.assertIn("| scorecard | developer |", (self.out / "cold-load.md").read_text(encoding="utf-8"))
        self.assertIsNone(report["copy"])                                      # the copy is removed after

    def test_FR_PRF1_AC_12_a_first_read_over_the_budget_fails_and_a_failed_route_is_not_measured(self) -> None:
        rows = [{"route": "scorecard", "first": {"seconds": 7.5}, "second": {"seconds": 0.1}},
                {"route": "data", "first": {"seconds": "not measured", "why": "answered 500"},
                 "second": {"seconds": "not measured"}},
                {"route": "context map", "first": {"seconds": 0.4}, "second": {"seconds": 0.2}}]
        self.assertEqual([r["route"] for r in cold_load.over(rows, 5.0)], ["scorecard"])   # never "0" for a failure
        with mock.patch.object(cold_load, "run", return_value={"restart": {"rows": rows}, "over": rows[:1]}):
            self.assertEqual(cold_load.main(["--home", str(self.factory.home), "--out", str(self.out)]), 1)
        with mock.patch.object(cold_load, "run", return_value={"restart": {"rows": rows}, "over": []}):
            self.assertEqual(cold_load.main(["--home", str(self.factory.home), "--out", str(self.out)]), 0)
        self.assertEqual(cold_load.main(["--home", str(self.tmp / "no-home"), "--out", str(self.out)]), 2)


if __name__ == "__main__":
    unittest.main()
