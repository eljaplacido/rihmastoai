"""Health over 30 days (FR-HLT2-AC-5): each day's checks by realness from the runs and their causes (judged noise
passes, a setup gap is not measured, never failed or zero), each check carried forward until it runs again, runs
older than the window left out, one run gives the empty state with the next run, the events that moved it, the
target met for the project's type (a game targets licences, documents-only only the secret scan), every project's
sparkline, the routes' shapes and Ask Rihma's answer.

Generic fixtures: a project made in a temporary home; runs recorded with a clock moved by hand.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import health_timeline as ht  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

WHO = {"person": "Dana Example", "persona": "developer"}


class TimelineCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Shop")

    def ran(self, key: str, verdict: str, cause: str | None = None, **more) -> None:
        out = {"verdict": verdict, "summary": f"{key} {verdict}", "evidence": [], **more}
        if cause:
            out["cause"] = cause
        if key not in cstore.enabled(self.p):
            cstore.enable(self.p, key, **WHO)
        cstore.record(self.p, key, cstore.enabled(self.p)[key], out, via="person", **WHO)

    def story(self) -> None:
        """Day 1: the secret scan finds a confirmed key and CI is not measured; day 3: the scan passes."""
        cstore.enable(self.p, "secrets", **WHO)
        self.ran("secrets", "failed", "secrets_real")
        self.ran("ci", "not measured", "ci_repo_unknown")
        self.clock.advance(days=2)
        self.ran("secrets", "passed")


class SeriesTest(TimelineCase):
    def test_FR_HLT2_AC_5_day_buckets_by_cause_with_carry_forward(self):
        self.story()
        s = ht.series(self.p, 30)
        days = {d["day"]: d for d in s["days"]}
        self.assertEqual(list(days), ["2026-11-22", "2026-11-23", "2026-11-24"])
        self.assertEqual((days["2026-11-22"]["real"], days["2026-11-22"]["not_measured"]), (1, 1))
        self.assertEqual(days["2026-11-23"]["checks"], {"secrets": "real", "ci": "not_measured"})   # carried
        self.assertEqual((days["2026-11-24"]["passed"], days["2026-11-24"]["real"],
                          days["2026-11-24"]["not_measured"]), (1, 0, 1))
        self.assertIsNone(s["empty"])
        self.assertEqual(s["runs"], 3)

    def test_FR_HLT2_AC_5_judged_noise_passes_and_a_setup_gap_is_never_failed(self):
        self.assertEqual(ht.state_of(self.p, {"verdict": "failed", "cause": "secrets_noise"}), "passed")
        self.assertEqual(ht.state_of(self.p, {"verdict": "failed", "cause": "ci_repo_unknown"}), "not_measured")
        self.assertEqual(ht.state_of(self.p, {"verdict": "not measured"}), "not_measured")

    def test_FR_HLT2_AC_5_runs_older_than_the_window_are_left_out(self):
        self.ran("secrets", "failed", "secrets_real")
        self.clock.advance(days=40)
        self.ran("secrets", "passed")
        self.ran("ci", "passed")
        s = ht.series(self.p, 30)
        self.assertEqual(s["runs"], 2)
        self.assertEqual([d["day"] for d in s["days"]], ["2027-01-01"])
        self.assertEqual(s["days"][0]["real"], 0)

    def test_FR_HLT2_AC_5_one_run_gives_the_empty_reason_with_the_next_run(self):
        cstore.enable(self.p, "secrets", every="1d", **WHO)
        self.ran("secrets", "passed")
        s = ht.series(self.p, 30)
        self.assertEqual(s["empty"], "One run so far (2026-11-22). The trend draws from the second run; next "
                                     "scheduled run 2026-11-23T12:00Z.")

    def test_FR_HLT2_AC_5_the_events_that_moved_it_are_listed_with_their_ledger_record(self):
        self.story()
        s = ht.series(self.p, 30)
        kinds = [e["kind"] for e in s["events"]]
        self.assertIn("check_enabled", kinds)
        e = next(e for e in s["events"] if e["kind"] == "check_enabled")
        self.assertEqual(e["said"], "turned on: secrets by Dana Example")
        self.assertTrue(e["ref"].startswith("L-"))

    def test_FR_HLT2_AC_5_batch_runs_from_factory_ledger_appear_in_project_events(self):
        from kernel import checks_batch
        from kernel.learn import factory_project

        home = factory_project(self.factory)
        home.log(checks_batch.RECORD, {"batch": "B-1", "n": 1, "ran": 1, "projects": [self.p.pid],
                                       "person": WHO["person"], "persona": WHO["persona"]})
        other = self.new(title="Other")
        home.log(checks_batch.RECORD, {"batch": "B-2", "n": 1, "ran": 1, "projects": [other.pid],
                                       "person": WHO["person"], "persona": WHO["persona"]})
        evs = [e for e in ht.series(self.p, 30)["events"] if e["kind"] == "checks_batch_ran"]
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0].get("ledger"), "_factory")
        self.assertTrue(evs[0]["ref"].startswith("L-"))

    def test_FR_HLT2_AC_5_target_met_is_the_suggested_kinds_ok_now(self):
        self.story()
        t = ht.series(self.p, 30)["target"]
        self.assertEqual(t["kinds"], ["tests", "ci", "dependencies", "secrets"])
        self.assertEqual((t["met"], t["of"], t["ok"]), (1, 4, ["secrets"]))

    def test_FR_HLT2_AC_5_a_game_targets_licences_and_documents_only_targets_secrets(self):
        from kernel.checks.recommend import for_project

        self.p.update_meta(profile="game")
        self.assertIn("licences", for_project(self.p)["kinds"])
        docs = self.new(title="Handbook")
        docs.update_meta(profile="knowledge_tooling")
        self.assertEqual(for_project(docs)["kinds"], ["secrets"])

    def test_FR_HLT2_AC_5_every_projects_sparkline(self):
        self.story()
        self.new(title="Blog")
        f = ht.factory_series(self.factory, 30)
        rows = {r["title"]: r for r in f["projects"]}
        self.assertEqual([d["real"] for d in rows["Shop"]["days"]], [1, 1, 0])
        self.assertEqual((rows["Blog"]["runs"], rows["Blog"]["days"]), (0, []))


class TimelineRoutesTest(TimelineCase):
    def api(self):
        from cockpit.health_more_routes import HealthMoreRoutes

        p, factory = self.p, self.factory

        class Api(HealthMoreRoutes):
            def _health_project(self, pid):
                return p

        api = Api()
        api.factory = factory
        return api

    def test_FR_HLT2_AC_5_the_routes_answer_the_series_and_refuse_a_bad_window(self):
        from cockpit import server

        self.story()
        code, out = self.api().get_health_trend(self.p.pid, {"days": "30"})
        self.assertEqual((code, out["window"], len(out["days"])), (200, 30, 3))
        code, out = self.api().get_checks_trend({"days": "7"})
        self.assertEqual((code, out["window"]), (200, 7))
        for bad in ("0", "91", "x"):
            with self.assertRaises(server.ApiError):
                self.api().get_health_trend(self.p.pid, {"days": bad})


class TimelineChatTest(TimelineCase):
    def test_FR_HLT2_AC_5_ask_how_health_changed_this_month(self):
        from kernel import health_acts_chat

        self.story()
        got = health_acts_chat.answer(self.factory, "How has health changed this month?", self.p, "developer")
        self.assertIn("Shop over 30 days: 1 real failure(s) on 2026-11-22, 0 now (better)", got["answer"])
        self.assertIn("The worst day: 2026-11-23 (1)", got["answer"])
        self.assertIn("turned on: secrets", got["answer"])
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/checks", "control": "health_timeline"})

    def test_FR_HLT2_AC_5_ask_with_one_run_says_the_empty_state_and_across_projects(self):
        from kernel import health_acts_chat

        self.ran("secrets", "passed")
        got = health_acts_chat.answer(self.factory, "is it getting better?", self.p, "developer")
        self.assertIn("One run so far", got["answer"])
        every = health_acts_chat.answer(self.factory, "health over the last 30 days", None, "developer")
        self.assertIn("- Shop: 0 real then, 0 now (1 runs)", every["answer"])


if __name__ == "__main__":
    unittest.main()
