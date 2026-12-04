"""Deploy, GitHub and database sync alerts (M-015, FR-SYA1): a failed production release is a critical deploy alert
with its next step; GitHub that cannot be read is a github alert (an info when only the CI check could not read it, a
warning when the token is refused); a failed data connection is a database alert; nothing set up raises nothing, and
a later pass clears the alert. The bell names the new kinds. Invented fixtures."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_drift, sync_alerts, sync_alerts_chat, sync_alerts_more  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import write_json  # noqa: E402


def mine(project, category=None):
    return [a for a in sync_alerts_more.alerts(project) if category is None or a["category"] == category]


class MoreAlertsTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Loans")

    def release(self, n, state, **more):
        write_json(self.p.path("releases", f"{n}.json"), {"release": n, "state": state, "revision": "a" * 40,
                                                          "steps": [], **more})

    def conn(self, iid, label, ok, why):
        self.p.log("connection_tested", {"id": iid, "label": label, "ok": ok, "why": why, "person": "Aino",
                                         "persona": "it", "project": self.p.pid})

    def check_result(self, key, kind, verdict, summary):
        write_json(self.p.path("checks.json"), {"enabled": {key: {"kind": kind, "config": {}}}})
        write_json(self.p.path("checks", "results.json"),
                   {key: [{"verdict": verdict, "summary": summary, "at": "2026-11-22T12:00:00+00:00"}]})

    def test_FR_SYA1_AC_1_a_failed_production_release_is_a_critical_deploy_alert_with_its_next_step(self):
        self.release(1, "done")
        self.release(2, "failed", failed_step="canary:production", reason="the canary answered 500")
        got = mine(self.p, "deploy")
        self.assertEqual(len(got), 1, got)
        a = got[0]
        self.assertEqual((a["severity"], a["blocking"], a["next"]["label"]), ("critical", True, "Open the release"))
        self.assertIn("Release 2 failed in production in Loans", a["title"])
        self.assertIn("canary answered 500", a["detail"])
        self.release(3, "done")                                            # a later done release clears it
        self.assertEqual(mine(self.p, "deploy"), [])
        self.release(4, "failed", failed_step="smoke:staging", reason="smoke failed")
        self.assertEqual(mine(self.p, "deploy")[0]["severity"], "warning")  # blocker-only: not production
        said_staging = [{"category": "deploy", "environment": "staging", "title": "Staging is failing"}]
        self.assertEqual(sync_alerts_more.alerts(self.p, said_staging), [])  # same env not said twice
        self.release(5, "failed", failed_step="canary:production", reason="prod canary 500")
        prod_kept = [a for a in sync_alerts_more.alerts(self.p, said_staging) if a["category"] == "deploy"]
        self.assertEqual(len(prod_kept), 1, "staging failure must not suppress a critical production release failure")
        self.assertEqual(prod_kept[0]["severity"], "critical")
        said_prod = [{"category": "deploy", "environment": "production", "title": "Production is failing"}]
        self.assertEqual(sync_alerts_more.alerts(self.p, said_prod), [])     # same env suppressed

    def test_FR_SYA1_AC_2_github_that_cannot_be_read_is_a_github_alert(self):
        self.check_result("ci", "ci", "not measured",
                          "not measured: the GitHub API could not be reached (URLError) (GitHub API)")
        info = mine(self.p, "github")
        self.assertEqual((len(info), info[0]["severity"], info[0]["next"]["control"]), (1, "info", "connect_test"))
        self.check_result("ci", "ci", "not measured", "not measured: the GitHub API answered 401 for org/app")
        self.assertEqual(mine(self.p, "github")[0]["severity"], "warning")
        self.check_result("ci", "ci", "not measured", "not measured: no finished run on main (GitHub API)")
        self.assertEqual(mine(self.p, "github"), [])                        # nothing ran yet: not unreadable
        self.conn("connector:github", "GitHub connector", False, "gh auth status: the token is refused")
        got = mine(self.p, "github")
        self.assertEqual((len(got), got[0]["severity"]), (1, "warning"))
        self.conn("connector:github", "GitHub connector", True, "signed in")
        self.assertEqual(mine(self.p, "github"), [])                        # a later pass clears it

    def test_FR_SYA1_AC_2_platform_wide_github_connection_test_raises_and_clears_alert(self):
        home = factory_project(self.factory, create=True)
        home.log("connection_tested", {"id": "connector:github", "label": "GitHub", "ok": False,
                                       "why": "GitHub API answered 401", "person": "Ilkka", "persona": "it",
                                       "project": None})
        home.log("connection_tested", {"id": "integration:otherdb", "label": "other (postgres)", "ok": False,
                                       "why": "down", "person": "Ilkka", "persona": "it", "project": "other-proj"})
        got = mine(self.p, "github")
        self.assertEqual(len(got), 1, got)
        self.assertIn("refuses the token", got[0]["title"])
        self.assertEqual(mine(self.p, "database"), [], "another project's _factory test must not leak here")
        inv = agent_drift.investigate_sync(self.factory, self.p, fresh=True)
        self.assertTrue(any(a["category"] == "github" for a in inv["alerts"]), inv)
        home.log("connection_tested", {"id": "connector:github", "label": "GitHub", "ok": True,
                                       "why": "signed in", "person": "Ilkka", "persona": "it", "project": None})
        self.assertEqual(mine(self.p, "github"), [])

    def test_FR_SYA1_AC_2_sync_alerts_recognizes_github_and_database_categories(self):
        self.assertIn("github", sync_alerts.CATEGORIES)
        self.assertIn("database", sync_alerts.CATEGORIES)
        self.assertEqual(sync_alerts.category_of("show only GitHub alerts"), "github")
        self.assertEqual(sync_alerts.category_of("show only database alerts"), "database")
        self.conn("connector:github", "GitHub connector", False, "gh auth status: refused")
        self.conn("integration:orders", "orders (postgres)", False, "connection refused on 5432")
        gh = sync_alerts_chat.answer(self.factory, "show only GitHub alerts", self.p, "developer")
        self.assertIsNotNone(gh)
        self.assertIn("GitHub", gh["answer"])
        self.assertNotIn("postgres", gh["answer"])
        db = sync_alerts_chat.answer(self.factory, "show only database alerts", self.p, "developer")
        self.assertIsNotNone(db)
        self.assertIn("postgres", db["answer"])
        self.assertNotIn("GitHub", db["answer"])

    def test_FR_SYA1_AC_3_a_failed_data_connection_or_database_check_is_a_database_alert(self):
        self.conn("integration:orders", "orders (postgres)", False, "connection refused on 5432")
        got = mine(self.p, "database")
        self.assertEqual((len(got), got[0]["severity"], got[0]["next"]["label"]), (1, "warning", "Test connection"))
        self.conn("integration:orders", "orders (postgres)", True, "answered in 12 ms")
        self.assertEqual(mine(self.p, "database"), [])
        self.check_result("db", "database", "failed", "the orders database answered in 4100 ms, over 500")
        self.assertEqual([a["title"] for a in mine(self.p, "database")], ["The Database check failed in Loans"])

    def test_FR_SYA1_AC_4_nothing_set_up_raises_nothing_and_the_bell_names_the_kinds(self):
        self.assertEqual(mine(self.p), [])
        self.conn("model:demo-model", "demo-model", False, "no answer")    # not GitHub, not data: not said here
        self.assertEqual(mine(self.p), [])
        self.release(1, "failed", failed_step="canary:production", reason="the canary answered 500")
        cats = {a["category"] for a in agent_drift._project_alerts(self.p)}
        self.assertIn("deploy", cats)
        bell = (Path(__file__).resolve().parent.parent / "cockpit" / "static" / "alerts_bell.js").read_text("utf-8")
        for words in ('github: "GitHub"', 'database: "Database"', "alrt-next:"):
            self.assertIn(words, bell)


if __name__ == "__main__":
    unittest.main()
