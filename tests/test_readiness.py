"""Readiness now vs should in six areas (FR-RDY1-AC-1..3): what a project should have by its kind of work and its
maturity, what it has now from its own records (not measured said, never 0), and the same rows on the scorecard, the
cockpit's routes, Ask Rihma and the command line."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_assess import fixture_repo, mirrored, no_scanner  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assess, readiness, readiness_now, readiness_score, scorecard  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.cli import main  # noqa: E402


class ExpectedTest(FactoryTestCase):
    def test_FR_RDY1_AC_1_what_a_project_should_have_follows_its_kind_of_work_and_its_maturity(self):
        self.assertEqual(readiness.AREAS, ("tests", "ci", "deploy", "docs", "security", "structure"))
        self.assertEqual(readiness.LEVELS, ("none", "basic", "solid", "strict"))
        self.assertEqual(readiness.EXPECT[("local", "explore")]["deploy"], "none")
        self.assertEqual(readiness.EXPECT[("service", "production")]["tests"], "strict")
        self.assertEqual(readiness.EXPECT[("local", "production")]["deploy"], "none")   # local work deploys nothing
        p = self.new(maturity="production", title="Orders service")
        p.update_meta(profile="web_service")
        got = readiness.expected(self.factory, p)
        self.assertEqual((got["tests"]["level"], got["ci"]["level"], got["deploy"]["level"]),
                         ("strict", "strict", "solid"))
        self.assertEqual({r["source"] for r in got.values()}, {"default"})
        self.assertIn("web service", got["tests"]["why"])
        self.assertIn("production", got["tests"]["why"])
        plain = self.new(maturity="explore", title="A sketch")            # no profile: read as local work, said
        fam, why = readiness.family(plain)
        self.assertEqual((fam, why), ("local", readiness.UNKNOWN_FAMILY))
        self.assertEqual(readiness.expected(self.factory, plain)["ci"]["level"], "none")


class NowTest(FactoryTestCase):
    def test_FR_RDY1_AC_2_what_it_has_now_is_read_from_its_records_and_not_measured_is_never_none(self):
        fresh = self.new(title="Nothing read yet")
        now = readiness_now.now(fresh)
        self.assertEqual(set(now), set(readiness.AREAS))
        for area, row in now.items():
            self.assertTrue(row["why"], area)
            if row["level"] is None:
                self.assertFalse(row["measured"], area)
        rows = {r["area"]: r for r in readiness_score.rows(self.factory, fresh)}
        self.assertEqual(rows["tests"]["state"], "not_measured")
        self.assertIsNone(rows["tests"]["now"])                            # never "none" and never 0
        p = mirrored(self.factory, "Orders", fixture_repo("poor", self.tmp / "src"))
        self.assertEqual(readiness_now.now(p)["docs"]["level"], None)      # nothing assessed: docs not measured
        assess.assess(p, person="Aino", persona="developer", which=no_scanner)
        after = readiness_now.now(p)
        self.assertEqual(after["docs"]["level"], "none")                  # read, and nothing there: none, said
        self.assertIn("README", after["docs"]["why"])
        self.assertTrue(all(e["href"].startswith(f"#/p/{p.pid}/") for r in after.values() for e in r["evidence"]))
        cells = {r["area"]: r["state"] for r in readiness_score.rows(self.factory, p)}
        self.assertEqual(cells["docs"], "look")                          # one level under: look

    def test_FR_RDY1_AC_2_docs_reads_readme_on_mirrored_repo_and_unread_deploy_is_not_measured(self):
        good = mirrored(self.factory, "Warehouse", fixture_repo("good", self.tmp / "good_src"))
        assess.assess(good, person="Aino", persona="developer", which=no_scanner)
        now = readiness_now.now(good)
        self.assertEqual(now["docs"]["level"], "strict")
        self.assertIn("README: yes", now["docs"]["why"])
        # Assessment ran without a docs check and no inventory.json: docs is not measured, never "none".
        no_doc = self.new(title="Assessed without docs")
        f = readiness_now.Facts(no_doc)
        f.inv = None
        f.checks = {"cicd.release": "failed"}
        f.origin = None
        self.assertIsNone(readiness_now.docs(f)["level"])
        dep = readiness_now.deploy(f)
        self.assertIsNone(dep["level"])
        self.assertIn("deploy files: not read", dep["why"])
        self.assertNotIn("deploy files: 0", dep["why"])
        f.checks = {"cicd.release": "passed"}
        dep_rel = readiness_now.deploy(f)
        self.assertEqual(dep_rel["level"], "solid")
        self.assertIn("deploy files: not read", dep_rel["why"])
        self.assertNotIn("deploy files: 0", dep_rel["why"])


class SurfacesTest(FactoryTestCase):
    def test_FR_RDY1_AC_3_the_scorecard_ask_rihma_and_the_command_line_read_the_same_rows(self):
        self.assertEqual(scorecard.AREAS["readiness"], "kernel.readiness_score")
        p = mirrored(self.factory, "Orders", fixture_repo("poor", self.tmp / "src"))
        cols = readiness_score.PROVIDER.columns(p)
        self.assertEqual([c.key for c in cols], list(readiness.AREAS))
        cells = readiness_score.PROVIDER.cells(p)
        self.assertEqual(cells["tests"].state, "not_measured")
        table = readiness_score.table(self.factory, p)
        out = ask(self.factory, "Is this project ready?", persona="developer", project_id=p.pid)
        self.assertEqual((out["by"], out["matches"]), ("rule", ["readiness"]))
        self.assertIn(table["said"], out["answer"])
        self.assertEqual(out["navigate"]["control"], "run_assessment")   # not measured: the next step reads it
        self.assertEqual([x["args"]["op"] for x in out["propose"]], ["run_assessment"])
        tests_only = ask(self.factory, "now vs should for tests", persona="developer", project_id=p.pid)
        self.assertIn("Tests: now not measured", tests_only["answer"])
        across = ask(self.factory, "How ready is each project, is it ready?", persona="developer")
        self.assertIn("Readiness, worst first", across["answer"])
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(main(["--home", str(self.factory.home), "readiness", "show", p.pid, "--json"]), 0)
        self.assertEqual([r["state"] for r in json.loads(said.getvalue())["rows"]], [r["state"] for r in table["rows"]])


class RoutesTest(CockpitTestCase):
    def test_FR_RDY1_AC_3_the_cockpit_serves_the_rows_and_rihmastos_own_records_say_it_does_not_apply(self):
        p = self.new(title="Loans")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/readiness")
        self.assertEqual(status, 200, got)
        self.assertEqual([r["area"] for r in got["rows"]], list(readiness.AREAS))
        self.assertTrue(got["applies"])
        status, every, _ = self.call("GET", "/api/readiness")
        self.assertEqual(status, 200)
        self.assertIn(p.pid, [x["project"] for x in every["projects"]])
        status, own, _ = self.call("GET", "/api/projects/_factory/readiness")
        self.assertEqual((status, own["applies"]), (200, False))
        status, grid, _ = self.call("GET", f"/api/scorecard?area=readiness&project={p.pid}&fresh=1")
        self.assertEqual(status, 200, grid)                                # the same cells on the scorecard
        self.assertEqual([c["key"] for c in grid["columns"]], list(readiness.AREAS))


if __name__ == "__main__":
    unittest.main()
