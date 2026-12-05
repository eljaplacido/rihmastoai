"""Insights "Now vs should" by perspective (FR-INS2-AC-2): security, CI/CD, maintenance, compliance, architecture,
own tests, infra / IT and spec and trace, across projects (rows: projects, worst first) and inside one project
(rows: the whole project, then its code areas, the assessment's findings placed by path), each cell from its own
records with an evidence link; a perspective never set up says so with its fix, never 0; Ask Rihma's answers and
the route. The adopted game of tests/insights_lens_fixture.py; no network, no model.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, insights_lens, insights_matrix_chat, itops, scorecard  # noqa: E402
from kernel.insights import matrix as kmatrix  # noqa: E402

KEYS = ["security", "cicd", "maintenance", "compliance", "architecture", "tests", "infra", "trace"]
BY = {"person": "Aino Example", "persona": "developer"}


def cells(m, label):
    return next(r for r in m["rows"] if r["label"] == label)["cells"]


class Base(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)
        self.plain = fx.plain(self)


class ColumnsAndRowsTest(Base):
    def test_FR_INS2_AC_2_the_columns_are_the_eight_perspectives_the_personas_first(self):
        self.assertEqual([k for k, _ in kmatrix.PERSPECTIVES], KEYS)
        dev = kmatrix.matrix(self.factory, None, "developer")["columns"]
        self.assertEqual([c["key"] for c in dev][:3], ["tests", "cicd", "maintenance"])
        self.assertEqual(sorted(c["key"] for c in dev), sorted(KEYS))
        self.assertEqual([c["focus"] for c in dev], [True] * 3 + [False] * 5)
        bo = kmatrix.matrix(self.factory, None, "business_owner")["columns"]
        self.assertEqual([c["key"] for c in bo][:2], ["security", "compliance"])
        self.assertEqual([c["key"] for c in kmatrix.columns("it")][:2], ["infra", "cicd"])
        self.assertEqual([c["key"] for c in kmatrix.columns("compliance")][:3], ["compliance", "security", "trace"])
        self.assertEqual([c["key"] for c in kmatrix.columns("stakeholder")][:2], ["security", "compliance"])
        self.assertIn("developer", next(c for c in dev if c["key"] == "tests")["personas"])

    def test_FR_INS2_AC_2_across_projects_the_rows_are_projects_worst_first_each_with_its_commits(self):
        m = kmatrix.matrix(self.factory, None, "developer")
        self.assertEqual(m["scope"], "factory")
        self.assertEqual({r["label"] for r in m["rows"]}, {fx.TITLE, fx.PLAIN})
        self.assertTrue(all(r["kind"] == "project" for r in m["rows"]))
        ranks = [scorecard.RANK[r["worst"]] for r in m["rows"]]
        self.assertEqual(ranks, sorted(ranks))
        game = next(r for r in m["rows"] if r["label"] == fx.TITLE)
        self.assertEqual(game["commits_30"], {"days_30": 1, "days_7": 0})
        self.assertIsNone(next(r for r in m["rows"] if r["label"] == fx.PLAIN)["commits_30"])   # not read: never 0
        self.assertTrue(m["line"].startswith("2 projects by perspective"))

    def test_FR_INS2_AC_2_inside_a_project_the_rows_are_its_areas_with_findings_placed_by_path(self):
        m = kmatrix.matrix(self.factory, self.game, "developer")
        self.assertEqual((m["rows"][0]["kind"], m["rows"][0]["label"]), ("project", fx.TITLE))
        areas = [r["label"] for r in m["rows"][1:]]
        self.assertTrue(set(areas) >= {"server", "tests", "data", "infra"}, areas)
        self.assertTrue(all(r["kind"] == "area" for r in m["rows"][1:]))
        server, tests, data = cells(m, "server"), cells(m, "tests"), cells(m, "data")
        self.assertEqual((server["security"]["state"], server["security"]["count"]), ("look", 1))
        self.assertIn("Container runs as root", server["security"]["reason"])
        self.assertIn("Credential with a known format", tests["security"]["reason"])
        self.assertEqual(data["security"]["state"], "ok")                       # no finding points into it
        self.assertEqual(data["trace"]["label"], "4 of 4 tested")              # its stated behaviours name tests
        self.assertEqual(server["tests"]["state"], "na")                       # tests are the whole project's
        self.assertEqual(tests["tests"], m["rows"][0]["cells"]["tests"])        # a test folder carries its cell
        self.assertEqual(server["infra"]["state"], "look")                      # its container runs as root

    def test_FR_INS2_AC_2_every_cell_has_an_evidence_href_and_a_reason_when_it_is_a_problem(self):
        for project in (None, self.game, self.plain):
            m = kmatrix.matrix(self.factory, project, "it")
            for r in m["rows"]:
                self.assertTrue(r["href"].startswith("#/"), r)
                self.assertEqual(set(r["cells"]), set(KEYS))
                for key, c in r["cells"].items():
                    self.assertTrue(str(c["evidence_href"]).startswith("#/"), (r["label"], key, c))
                    self.assertIn(c["state"], scorecard.STATES, c)
                    if c["state"] in scorecard.PROBLEMS:
                        self.assertTrue(c["reason"], (r["label"], key, c))
                    self.assertEqual(c["why"], c["reason"])


class CellsTest(Base):
    def test_FR_INS2_AC_2_with_no_assessment_the_cells_say_not_set_up_with_its_fix_never_zero(self):
        self.plain.update_meta(attached={"repo": str(self.tmp / "garden")})      # it has code, never assessed
        row = cells(kmatrix.matrix(self.factory, None, "business_owner"), fx.PLAIN)
        for key in ("security", "cicd", "maintenance", "compliance", "architecture"):
            self.assertEqual((row[key]["state"], row[key]["label"], row[key]["op"]), ("gap", "not set up",
                                                                                     "run_assessment"), key)
            self.assertIsNone(row[key]["count"])
            self.assertNotIn(" 0 ", f" {row[key]['label']} {row[key]['reason']} ")
        self.assertEqual((row["trace"]["state"], row["trace"]["op"]), ("gap", "align_scan"))

    def test_FR_INS2_AC_2_the_tests_cell_follows_healths_cause_a_setup_gap_is_not_measured(self):
        self.game.write("checks.json", {"enabled": {"tests": {"kind": "tests", "by": BY}}})
        run = {"at": "2026-11-21T10:00:00Z", "verdict": "failed", "summary": "pytest: exit 2"}
        self.game.write("checks/results.json", {"tests": [run | {"cause": "tests_wrong_folder"}]})
        fx.clear()
        c = cells(kmatrix.matrix(self.factory, None, "developer"), fx.TITLE)["tests"]
        self.assertEqual(c["state"], "not_measured")
        self.assertIn("Tests run from the wrong folder", c["reason"])
        self.game.write("checks/results.json", {"tests": [run | {"cause": "tests_failing",
                                                                 "summary": "2 failed"}]})
        fx.clear()
        c = cells(kmatrix.matrix(self.factory, None, "developer"), fx.TITLE)["tests"]
        self.assertEqual((c["state"], c["evidence_href"]), ("failing", f"#/p/{self.game.pid}/checks?explain=tests"))

    def test_FR_INS2_AC_2_infra_comes_from_its_it_check_set_and_trace_from_the_alignment(self):
        c = cells(kmatrix.matrix(self.factory, None, "it"), fx.TITLE)
        got = itops.check_set(self.game)
        on = sum(1 for r in got["checks"] if r["enabled"])
        self.assertEqual(c["infra"]["label"], f"{on} of {len(got['checks'])} on")
        self.assertEqual(c["infra"]["evidence_href"], f"#/p/{self.game.pid}/itops")
        self.game.write("alignment/scan.json", {"n": 1, "proposal": {"items": [], "counts": {"gaps": 3}}})
        trace = cells(kmatrix.matrix(self.factory, None, "it"), fx.TITLE)["trace"]
        self.assertEqual(trace["state"], "look")
        self.assertIn("3 gap(s) in the alignment's last read", trace["reason"])
        self.assertEqual(trace["evidence_href"], f"#/p/{self.game.pid}/align")

    def test_FR_INS2_AC_2_the_lens_carries_the_matrix_and_keeps_the_area_aggregate_as_by_area(self):
        m = insights_lens.lens(self.factory, "developer", self.game)
        self.assertEqual(m["matrix"]["scope"], "project")
        self.assertEqual([c["key"] for c in m["matrix"]["columns"]][0], "tests")
        self.assertTrue(m["grid"]["columns"])                                  # By area stays beside it
        self.assertEqual(insights_lens.lens(self.factory, "it")["matrix"]["scope"], "factory")


class AskTest(Base):
    def test_FR_INS2_AC_2_ask_rihma_names_the_worst_cells_of_a_perspective_or_an_area_with_the_next_step(self):
        out = insights_matrix_chat.answer(self.factory, "How does security stand across my projects?", self.game,
                                          "business_owner")
        self.assertEqual((out["by"], out["navigate"]["control"]), ("rule", "insights_perspective"))
        self.assertTrue(out["answer"].startswith("Security on 2 projects: 1 to act on"), out["answer"])
        self.assertIn("Container runs as root", out["answer"])
        self.assertIn("Next:", out["answer"])
        self.assertEqual(out["navigate"]["route"], "#/insights?lens=business_owner")
        areas = insights_matrix_chat.answer(self.factory, f"Which areas of {fx.TITLE} need what?", None, "developer")
        self.assertIn("- server: ", areas["answer"])
        self.assertEqual(areas["navigate"]["route"], f"#/p/{self.game.pid}/insights?lens=developer")
        self.assertTrue(areas["propose"])
        self.plain.update_meta(attached={"repo": str(self.tmp / "garden")})
        comp = insights_matrix_chat.answer(self.factory, "now vs should for compliance", self.plain, "compliance")
        self.assertEqual(comp["propose"][0]["args"]["op"], "run_assessment")     # not set up: assess it
        self.assertIsNone(insights_matrix_chat.answer(self.factory, "How do my projects stand?", None, "it"))
        whole = assistant.ask(self.factory, "How does security stand across my projects?", persona="business_owner")
        self.assertEqual(whole.get("matches"), ["insights_perspective"], whole.get("answer"))


class NothingMeasuredTest(FactoryTestCase):
    def test_FR_INS2_AC_2_projects_with_no_code_are_not_measured_never_as_they_should_be(self):
        fx.clear()
        self.addCleanup(fx.clear)
        garden = self.factory.new_project("Garden")
        self.factory.new_project("Harbour")
        m = kmatrix.matrix(self.factory, None, "developer")
        self.assertNotIn("as it should be", m["line"])
        self.assertNotIn("as it should be", kmatrix.matrix(self.factory, garden, "developer")["line"])
        for q, here in (("set up CI across my projects", None), ("how does CI/CD stand here?", garden),
                        ("how does security stand across my projects?", None)):
            out = insights_matrix_chat.answer(self.factory, q, here, "developer")
            self.assertNotIn("as it should be", out["answer"], q)
            self.assertIn("not measured", out["answer"], q)
            self.assertIn("no code to assess yet", out["answer"], q)
            self.assertIn("Next:", out["answer"], q)
            self.assertTrue(out["propose"], q)
        self.assertEqual(kmatrix.unmeasured(m, key="cicd")["cell"]["state"], "na")


class RoutesTest(CockpitTestCase):
    def test_FR_INS2_AC_2_the_route_serves_the_matrix_across_projects_and_inside_one(self):
        fx.clear()
        self.addCleanup(fx.clear)
        g = fx.game(self)
        status, out, _ = self.call("GET", "/api/insights/matrix?persona=developer")
        self.assertEqual(status, 200, out)
        self.assertEqual([c["key"] for c in out["columns"]][0], "tests")
        status, out, _ = self.call("GET", f"/api/insights/matrix?persona=it&project={g.pid}")
        self.assertEqual((status, out["scope"], out["rows"][0]["kind"]), (200, "project", "project"))
        self.assertEqual(self.call("GET", "/api/insights/matrix?persona=wizard")[0], 400)


if __name__ == "__main__":
    unittest.main()
