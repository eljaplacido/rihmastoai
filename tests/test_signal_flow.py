"""The Square's flow said honestly (FR-SIG1-AC-4): who was told and on what basis, what is fixed but not said back
yet, what was fixed outside Rihmasto, and how long fixing took (not measured when no record says both dates, never
0); the stream's told and untold filters show exactly those records; the five count-only lanes are gone."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from kernel import signal_flow_more as sfm  # noqa: E402
from kernel import signal_view  # noqa: E402

STATIC = Path(__file__).resolve().parent.parent / "cockpit" / "static"


def rec(ref: str, **kw) -> dict:
    base = {"ref": ref, "id": ref.split(":")[-1], "source": ref.split(":")[0], "family": "testers", "status": "open",
            "kind": "report", "at": "2026-11-01T10:00:00Z", "who": "a player", "text": ref, "area": None}
    return base | kw


def fixture() -> list[dict]:
    return [
        rec("tryit:C-001", status="fixed", fixed_at="2026-11-04T10:00:00Z"),                       # told on Try it
        rec("SS-1:FB-1", source="SS-1", family="rihmasto", status="fixed", live=True,
            fixed_at="2026-11-11T10:00:00Z"),                                                         # live: told
        rec("SS-1:FB-2", source="SS-1", family="rihmasto", status="fixed", live=False,
            fixed_at="2026-11-09T10:00:00Z"),                                                         # not live yet
        rec("SS-2:#7", source="SS-2", family="issues", kind="issue", status="closed"),              # GitHub tells
        rec("SS-3:r1", source="SS-3", status="fixed", at=None),                                     # its own record
        rec("SS-3:r2", source="SS-3"),                                                                # still open
    ]


class FlowTest(unittest.TestCase):
    def test_FR_SIG1_AC_4_the_flow_says_who_was_told_and_how_long_fixing_took(self) -> None:
        recs = fixture()
        self.assertEqual([sfm.told(r) for r in recs], ["tryit", "loop_live", None, "tracker_closed", None, None])
        fl = signal_view.flow(recs, [])
        self.assertEqual(fl["told_by"], {"tryit": 1, "loop_live": 1, "tracker_closed": 1})
        self.assertEqual(fl["fixed_not_told"], 2)                     # Rihmasto's not live, and the file's own fix
        self.assertEqual(fl["fixed_outside"], 2)                      # the closed issue and the file's own fix
        self.assertEqual(fl["median_days_to_fixed"], 8.0)             # 3, 8 and 10 days: the median of those dated
        told = next(s for s in fl["steps"] if s["id"] == "told")
        self.assertEqual(told["count"], 3)
        self.assertIn("1 on Try it", told["basis"])
        self.assertIn("1 live in Rihmasto", told["basis"])
        self.assertIsNone(sfm.median_days([rec("SS-3:r9", status="fixed")]))   # no dates: not measured, never 0
        shown = signal_view._filtered(recs, {"state": "told"}, [])
        self.assertEqual(sorted(r["ref"] for r in shown), ["SS-1:FB-1", "SS-2:#7", "tryit:C-001"])
        untold = signal_view._filtered(recs, {"state": "untold"}, [])
        self.assertEqual(sorted(r["ref"] for r in untold), ["SS-1:FB-2", "SS-3:r1"])

    def test_FR_SIG1_AC_4_a_person_marking_told_counts_on_its_own_basis(self) -> None:
        r = rec("SS-3:r1", source="SS-3", status="fixed", told={"by": "Aino", "at": "2026-11-12"})
        self.assertEqual(sfm.told(r), "marked")
        self.assertEqual(sfm.basis_said({}), "nobody was told yet by any record Rihmasto reads")

    def test_FR_SIG1_AC_4_the_square_draws_the_flow_strip_not_the_five_lanes(self) -> None:
        screens = (STATIC / "screens.js").read_text(encoding="utf-8")
        self.assertNotIn("squareLanes(", screens)
        self.assertNotIn("squareLanes", (STATIC / "square.js").read_text(encoding="utf-8"))
        strip = (STATIC / "square_signals.js").read_text(encoding="utf-8")
        self.assertIn('told: { state: "told" }', strip)
        self.assertIn('state: "untold"', (STATIC / "square_signal_tools.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
