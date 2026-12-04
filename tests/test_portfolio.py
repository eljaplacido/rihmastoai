"""The portfolio matrix (FR-PFL1): every project a person may see, one row each, worst first, from what is kept and
never scanning: its 14 days of activity (not measured when never scanned, never zeros), its last scan's age and
whether it is stale (over a week, or a person acted after it), its open work and the scorecard's cells; the stale
ones are what the scan fix scans; GET /api/portfolio serves it."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import portfolio  # noqa: E402

COLUMNS = [{"key": "health", "label": "Health", "why": "its checks"}]


def score(rows: dict[str, str]) -> dict:
    return {"columns": COLUMNS, "rows": [{"project": pid, "worst": state, "cells": {"health": {
        "state": state, "label": state, "why": "", "evidence_href": f"#/p/{pid}/checks"}}} for pid, state in
        rows.items()]}


class Portfolio:
    """Folders are here (no repository is read), the scorecard says what the test gives, scans are written."""

    def setUp(self) -> None:
        super().setUp()
        self.states: dict[str, str] = {}
        for target, kw in (("kernel.project_scan.readable", {"return_value": [{"path": "here"}]}),
                           ("kernel.status_area._has_folder", {"return_value": True}),
                           ("kernel.scorecard.recent", {"side_effect": lambda *a, **k: score(self.states)})):
            patcher = mock.patch(target, **kw)
            patcher.start()
            self.addCleanup(patcher.stop)

    def scanned(self, p, *, daily: list[int] | None = None, counts: dict | None = None, n: int = 1) -> None:
        p.write(f"scans/SCAN-{n:04d}.json", {
            "id": f"SCAN-{n:04d}", "at": self.factory.clock.stamp(),
            "roots": [{"path": "here", "activity": {"here": True, "daily": daily or [0] * 14, "unit": "commits",
                                                    "recent": sum((daily or [0])[-7:])}}],
            "counts": counts or {"backlog": 2, "in_progress": 1, "done": 4}})


class RowsTest(Portfolio, FactoryTestCase):
    def test_FR_PFL1_AC_1_never_scanned_is_not_measured_never_zero(self) -> None:
        p = self.new(title="Shop")
        row = portfolio.rows(self.factory)["rows"][0]
        self.assertEqual(row["project"], p.pid)
        self.assertIsNone(row["activity"])
        self.assertIsNone(row["open_work"])
        self.assertTrue(row["scanned"]["never"])
        self.assertEqual(row["scanned"]["why"], "never scanned")

    def test_FR_PFL1_AC_2_activity_summed_and_open_work_counted(self) -> None:
        p = self.new(title="Shop")
        p.write("scans/SCAN-0001.json", {"id": "SCAN-0001", "at": self.factory.clock.stamp(), "counts": {
            "backlog": 1, "done": 1}, "roots": [
                {"activity": {"here": True, "daily": [1] * 14, "unit": "commits"}},
                {"activity": {"here": True, "daily": [0] * 13 + [3], "unit": "commits"}},
                {"activity": {"here": False}}]})
        row = portfolio.rows(self.factory)["rows"][0]
        self.assertEqual(row["activity"]["daily"][-1], 4)
        self.assertEqual(row["activity"]["recent"], 10)
        self.assertEqual((row["activity"]["unit"], row["activity"]["folders"]), ("commits", 2))
        self.assertEqual(row["open_work"], 1)
        self.assertFalse(row["scanned"]["stale"])

    def test_FR_PFL1_AC_3_stale_over_a_week_or_when_a_person_acted_after_the_scan(self) -> None:
        old, acted, fresh = self.new(title="Old"), self.new(title="Acted"), self.new(title="Fresh")
        self.scanned(old)
        self.factory.clock.advance(days=8)
        self.scanned(acted)
        self.scanned(fresh)
        self.factory.clock.advance(hours=2)
        acted.log("card_moved", {"card": "C-1", "person": "Dana Developer", "persona": "developer"})
        fresh.log("check_ran", {"check": "secrets"})      # not a person's act
        rows = {r["title"]: r["scanned"] for r in portfolio.rows(self.factory)["rows"]}
        self.assertTrue(rows["Old"]["stale"])
        self.assertIn("scanned 8 days ago (over 7)", rows["Old"]["why"])
        self.assertTrue(rows["Acted"]["stale"])
        self.assertIn("a person acted on it", rows["Acted"]["why"])
        self.assertFalse(rows["Fresh"]["stale"])
        doc = portfolio.rows(self.factory)
        self.assertEqual(doc["scan"]["fix"], "status.scan")
        self.assertEqual(doc["scan"]["projects"], [old.pid], "the scan fix's own rule: over a week old or never")
        self.assertEqual(doc["scan"]["acted"], [acted.pid], "stale because a person acted: scanned on its own")
        self.assertEqual(doc["scan"]["count"], 2, "every stale row is scanned")

    def test_FR_PFL1_AC_4_worst_first_and_access_filtered(self) -> None:
        ok, failing, never = self.new(title="Calm"), self.new(title="Broken"), self.new(title="Unknown")
        self.scanned(ok)
        self.scanned(failing)
        self.states = {ok.pid: "ok", failing.pid: "failing"}
        doc = portfolio.rows(self.factory)
        self.assertEqual([r["title"] for r in doc["rows"]], ["Broken", "Unknown", "Calm"])
        self.assertEqual(doc["columns"], COLUMNS)
        self.assertEqual(doc["line"], "3 projects: 1 never scanned, 1 failing.")
        self.assertEqual(doc["rows"][0]["status"]["health"]["state"], "failing")
        seen = portfolio.rows(self.factory, may_see=lambda pid: pid != failing.pid)
        self.assertEqual([r["project"] for r in seen["rows"]], [never.pid, ok.pid])
        ok.update_meta(archived=True)
        self.assertNotIn(ok.pid, [r["project"] for r in portfolio.rows(self.factory)["rows"]])


class RouteTest(Portfolio, CockpitTestCase):
    def test_FR_PFL1_AC_5_get_api_portfolio_serves_the_rows_and_reads_again_after_a_scan(self) -> None:
        p = self.new(title="Shop")
        status, body, _ = self.call("GET", "/api/portfolio?persona=developer")
        self.assertEqual(status, 200, body)
        self.assertEqual([r["project"] for r in body["rows"]], [p.pid])
        self.assertTrue(body["rows"][0]["scanned"]["never"])
        self.assertEqual((body["days"], body["stale_days"]), (14, 7))
        self.scanned(p, daily=[2] * 14)
        _, again, _ = self.call("GET", "/api/portfolio?persona=developer")
        self.assertEqual(again["rows"][0]["activity"]["recent"], 14, "a new scan is read at once")
        _, dash, _ = self.call("GET", "/api/dashboard")
        self.assertEqual(dash["portfolio"], {"url": "/api/portfolio"})
        for lens in ("business", "operations"):
            _, lay, _ = self.call("GET", f"/api/layout?persona=business_owner&lens={lens}")
            self.assertIn("portfolio", [w["type"] for w in lay["default"]["widgets"]], lens)


if __name__ == "__main__":
    unittest.main()
