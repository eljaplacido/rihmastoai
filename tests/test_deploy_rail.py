"""The pipeline rail from real records (M-012 B, FR-ITR1): code and board from the work in progress and the open cards,
Health from the enabled checks, the local preview from the run command and the last Console run, staging and production
from the road, the last release there and open incidents. Not measured is never fine. Invented fixtures."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import change, deploy_rail, risk_chat  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

NOT_HERE = {"measured": False, "why": "no working copy here"}
WIP = {"measured": True, "work": {"total": 3}, "ahead": 2, "nudge": False}


def stops(project) -> dict:
    return {s["key"]: s for s in deploy_rail.rail(project)["stops"]}


def roads(*rows: dict) -> mock._patch:
    return mock.patch("kernel.road_settings.project_view", return_value={"environments": list(rows)})


class RailTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Orders", maturity="production")

    def test_FR_ITR1_AC_2_nothing_set_up_is_not_measured_or_idle_never_fine(self):
        with mock.patch("kernel.wip.read", return_value=NOT_HERE), roads():
            s = stops(self.p)
        self.assertEqual([x["key"] for x in deploy_rail.rail(self.p)["stops"]],
                         ["code", "health", "preview", "staging", "production"])
        self.assertEqual(s["code"]["state"], "not_measured")
        self.assertEqual(s["health"]["state"], "not_measured")
        self.assertEqual(s["preview"]["state"], "idle")
        self.assertEqual((s["staging"]["state"], s["production"]["state"]), ("idle", "idle"))
        self.assertTrue(all(x["state"] in deploy_rail.STATES for x in s.values()))

    def test_FR_ITR1_AC_2_the_rail_reads_wip_cards_checks_console_runs_roads_and_releases(self):
        change.submit(self.p, persona="product_owner", person="Aino", text="Export orders as CSV")
        self.p.write("checks.json", {"enabled": {"tests": {"kind": "tests"}, "ci": {"kind": "ci"}}})
        self.p.write("checks/results.json", {"tests": [{"at": "2026-12-01T10:00:00Z", "verdict": "passed"}],
                                             "ci": [{"at": "2026-12-01T10:00:00Z", "verdict": "failed"}]})
        self.p.update_meta(console={"commands": {"run": "python -m app"}})
        self.p.log("console_ran", {"person": "Aino", "persona": "developer", "command": "python -m app",
                                   "state": "done", "exit": 0})
        self.p.path("releases").mkdir(parents=True, exist_ok=True)
        (self.p.path("releases") / "1.json").write_text(json.dumps(
            {"release": 1, "maturity": "production", "state": "failed", "failed_step": "deploy:production",
             "revision": "abc", "steps": []}), encoding="utf-8")
        with mock.patch("kernel.wip.read", return_value=WIP), \
                roads({"environment": "staging", "road": "cloud-run", "ready": True, "missing": []},
                      {"environment": "production", "road": "cloud-run", "ready": False, "missing": ["a key"]}):
            s = stops(self.p)
        self.assertEqual(s["code"]["state"], "look")
        self.assertIn("3 uncommitted files", s["code"]["said"])
        self.assertIn("2 commits not pushed", s["code"]["said"])
        self.assertIn("1 open card", s["code"]["said"])
        self.assertEqual((s["health"]["state"], s["health"]["said"]), ("failing", "1 of 2 check(s) failing"))
        self.assertEqual(s["preview"]["state"], "ok")
        self.assertEqual(s["staging"]["state"], "ok")
        self.assertEqual(s["production"]["state"], "failing")
        self.assertIn("release 1 failed at deploy:production", s["production"]["said"])
        self.assertIn("1 missing", s["production"]["said"])
        self.assertEqual(s["production"]["href"], f"#/p/{self.p.pid}/releases")

    def test_FR_ITR1_AC_2_a_reader_that_fails_is_not_measured_with_why(self):
        with mock.patch("kernel.wip.read", side_effect=OSError("git is missing")), roads():
            s = stops(self.p)
        self.assertEqual(s["code"]["state"], "not_measured")
        self.assertIn("git is missing", s["code"]["said"])

    def test_FR_ITR1_AC_2_release_states_operate_health_and_board_tasks(self):
        self.p.write("contract.json", {"tasks": [{"id": "T-1"}, {"id": "T-2"}, {"id": "T-3"}]})
        self.p.write("tasks.json", {"T-1": {"status": "merged"}, "T-2": {"status": "escalated"},
                                    "T-3": {"status": "pending"}})
        clean_wip = {"measured": True, "work": {"total": 0}, "ahead": 0, "nudge": False}
        self.p.path("releases").mkdir(parents=True, exist_ok=True)
        (self.p.path("releases") / "1.json").write_text(json.dumps(
            {"release": 1, "maturity": "production", "state": "running", "revision": "abc", "steps": []}),
            encoding="utf-8")
        (self.p.path("releases") / "2.json").write_text(json.dumps(
            {"release": 2, "maturity": "pilot", "state": "queued", "revision": "abc", "steps": []}),
            encoding="utf-8")
        with mock.patch("kernel.wip.read", return_value=clean_wip), roads():
            s = stops(self.p)
        self.assertEqual(s["code"]["state"], "look")
        self.assertIn("2 open tasks", s["code"]["said"])
        self.assertIn("1 blocked", s["code"]["said"])
        self.assertEqual(s["production"]["state"], "look")
        self.assertEqual(s["staging"]["state"], "not_measured")
        (self.p.path("releases") / "3.json").write_text(json.dumps(
            {"release": 3, "maturity": "production", "state": "done", "rollback": {"reason": "500s"},
             "revision": "def", "steps": []}), encoding="utf-8")
        with mock.patch("kernel.wip.read", return_value=clean_wip), roads():
            self.assertEqual(stops(self.p)["production"]["state"], "failing")
        (self.p.path("releases") / "4.json").write_text(json.dumps(
            {"release": 4, "maturity": "production", "state": "done", "revision": "ghi", "steps": []}),
            encoding="utf-8")
        self.p.write("ops/tick.json", {"at": "2026-12-02T10:00:00Z", "probes": [
            {"environment": "production", "ok": False, "verdict": "failed", "reason": "HTTP 503"}]})
        with mock.patch("kernel.wip.read", return_value=clean_wip), roads():
            prod = stops(self.p)["production"]
        self.assertEqual(prod["state"], "failing")
        self.assertIn("HTTP 503", prod["said"])
        self.p.path("ops", "probes.jsonl").write_text(
            json.dumps({"environment": "production", "at": "2026-12-02T11:00:00Z", "ok": True,
                        "verdict": "passed"}) + "\n", encoding="utf-8")
        with mock.patch("kernel.wip.read", return_value=clean_wip), roads():
            prod_ok = stops(self.p)["production"]
        self.assertEqual(prod_ok["state"], "ok")
        self.assertIn("probe passed", prod_ok["said"])

    def test_FR_ITR1_AC_2_ask_rihma_says_where_it_is_stuck_from_the_rail(self):
        self.p.write("checks.json", {"enabled": {"ci": {"kind": "ci"}}})
        self.p.write("checks/results.json", {"ci": [{"at": "2026-12-01T10:00:00Z", "verdict": "failed"}]})
        with mock.patch("kernel.wip.read", return_value=NOT_HERE), roads():
            out = risk_chat.answer(self.factory, "where is it stuck?", self.p, "developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("Health & checks: failing", out["answer"])
        self.assertIn("Next step: open Health & checks", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/checks", "control": "deploy_rail_stop"})

    def test_FR_ITR1_AC_2_the_page_draws_the_real_rail_and_keeps_the_old_one_only_without_it(self):
        js = (REPO_ROOT / "cockpit" / "static" / "roads.js").read_text(encoding="utf-8")
        self.assertIn("pipelineRail(pid, v.environments, v.rail)", js)
        self.assertIn('"data-control": "deploy_rail_stop"', js)
        self.assertIn("not_measured", js)


class RouteTest(CockpitTestCase):
    def test_FR_ITR1_AC_2_the_project_roads_route_carries_the_rail(self):
        p = self.factory.new_project("Orders")
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/roads")
        self.assertEqual(status, 200, out)
        self.assertEqual([s["key"] for s in out["rail"]["stops"]], ["code", "health", "preview", "staging",
                                                                    "production"])


if __name__ == "__main__":
    unittest.main()
