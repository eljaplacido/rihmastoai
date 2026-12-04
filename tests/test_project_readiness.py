"""How ready a project is, area by area: now against what it should have (FR-STA1-AC-24).

A stand-in project never scanned or assessed is not measured in every area (never 0, never failed); after a scan
the areas its files show are measured; what it should have is the platform default by maturity unless the project
sets its own; each gap's fix is an operation that exists. The status route serves the same rows, and Ask Rihma
answers "is it ready?" with the first fix as a proposal. Every name here is invented.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_ops, project_readiness, project_scan  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
OPS = {"scan_project", "map_source", "read_sources", "run_assessment", "align_scan", "file_change"}


def rows(project):
    return {a["id"]: a for a in project_readiness.readiness(project)["areas"]}


class ReadinessTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)

    def test_FR_STA1_AC_24_never_scanned_or_assessed_is_not_measured_in_every_area(self):
        r = project_readiness.readiness(self.p)
        self.assertEqual([a["id"] for a in r["areas"]], ["tests", "ci", "deploy", "docs", "security", "structure"])
        self.assertEqual({a["now"]["state"] for a in r["areas"]}, {"not_measured"})
        self.assertEqual(r["measured"], 0)
        self.assertFalse(any(a["gap"] for a in r["areas"]))            # not measured is never a gap counted
        self.assertEqual(rows(self.p)["ci"]["fix"]["op"], "scan_project")
        self.assertEqual(rows(self.p)["security"]["fix"]["op"], "run_assessment")

    def test_FR_STA1_AC_24_a_scan_measures_what_its_files_show_with_fixes_that_exist(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        got = rows(self.p)
        self.assertEqual(got["deploy"]["now"]["state"], "ok")
        self.assertIn("AWS CDK", got["deploy"]["now"]["line"])
        self.assertEqual(got["ci"]["now"]["state"], "look")
        self.assertTrue(got["ci"]["gap"])
        self.assertEqual(got["structure"]["now"]["state"], "ok")
        self.assertEqual(got["tests"]["now"]["state"], "not_measured")
        for a in got.values():
            if a["fix"]:
                self.assertIn(a["fix"]["op"], OPS)
                self.assertIn(a["fix"]["op"], assistant_ops.OPS)
            self.assertIn(a["now"]["state"], ("ok", "look", "failing", "not_measured"))

    def test_FR_STA1_AC_24_should_is_the_platform_default_by_maturity_or_the_projects_own(self):
        self.assertEqual(rows(self.p)["ci"]["should"], {"line": "CI is optional", "scope": "platform",
                                                       "said": "platform default"})
        self.p.update_meta(maturity="production")
        self.assertEqual(rows(self.p)["ci"]["should"]["line"], "a CI workflow that runs the tests on every change")
        self.p.update_meta(expectations={"ci": "CI on every push to main, green before merge"})
        own = rows(self.p)["ci"]["should"]
        self.assertEqual((own["scope"], own["said"]), ("project", "this project"))
        self.assertEqual(rows(self.p)["docs"]["should"]["scope"], "platform")

    def test_FR_STA1_AC_24_ask_rihma_answers_readiness_with_the_first_fix_proposed(self):
        from kernel import assistant

        project_scan.scan(self.p, home=self.home, **DANA)
        out = assistant.ask(self.factory, "is Bookings ready?", persona="developer", project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("- Tests: not measured", out["answer"])
        self.assertIn("(platform default)", out["answer"])
        self.assertIn("Fix first: CI", out["answer"])
        self.assertEqual(out["navigate"]["control"], "readiness_fix")
        self.assertEqual(out["propose"][0]["args"]["op"], "file_change")
        self.assertIsNone(__import__("kernel.scan_readiness_chat", fromlist=["x"]).answer(
            self.factory, "is the release ready to cut a release?", self.p, "developer"))


class RouteTest(CockpitTestCase):
    def test_FR_STA1_AC_24_the_status_route_serves_readiness_proposals_and_gaps(self):
        p = self.new(title="Bookings")
        main = sf.main_repo(self.tmp / "bookings")
        p.update_meta(source_kind="adopted", upstream=str(main))
        p.write("adopted.json", {"source": str(main), "source_kind": "path", "default_branch": "main"})
        status, before, _ = self.call("GET", f"/api/projects/{p.pid}/status")
        self.assertEqual(status, 200, before)
        self.assertEqual(before["readiness"]["measured"], 0)
        self.assertFalse(before["gaps"]["scanned"])
        self.assertIsInstance(before["proposals"], list)
        self.call("POST", f"/api/projects/{p.pid}/scan", DANA)
        status, after, _ = self.call("GET", f"/api/projects/{p.pid}/status")
        self.assertGreater(after["readiness"]["measured"], 0)
        self.assertIn("criteria", [g["key"] for g in after["gaps"]["gaps"]])
