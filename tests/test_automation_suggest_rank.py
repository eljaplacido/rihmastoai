"""Automation suggestions ranked by evidence, and by a project's family (FR-AUM1-AC-15): a check failing for a real
reason that no automation tells anyone of is P1 with its run count; a failing CI read by Health is P1 to tell a
person; a weekly summary stays P3; a harness project is offered its nightly evals (unavailable, with the fix, while
no test command is known); Ask Rihma's portfolio answer leads with the P1."""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import automation_fixture as fx  # noqa: E402
from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_automation_map import World  # noqa: E402

from kernel import automation_chat as chat  # noqa: E402
from kernel import automation_score as score  # noqa: E402
from kernel import automation_suggest, automation_suggest_family  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

TOLD = {"name": "Tell me when a check fails", "trigger": {"kind": "event", "types": ["check_ran_failed"]},
        "action": {"kind": "change", "text": "{project}: a check failed"}}


def by_kind(factory) -> dict:
    return {f.kind: f for f in score.provide(factory)}


class RealFailureTest(World):
    def test_FR_AUM1_AC_15_a_real_failure_no_one_is_told_of_is_p1_with_its_run_count(self):
        fixes = by_kind(self.factory)
        streak = fixes["failing_streak"]
        self.assertEqual((streak.priority, streak.projects), ("P1", [self.loans.pid]))
        self.assertIn("the tests check failed 3 runs in a row, and no one is told", streak.evidence["said"])
        self.assertEqual(fixes["check_failed"].priority, "P1")
        self.assertTrue(all(f.priority == "P3" for k, f in fixes.items() if k in ("weekly_summary",
                                                                                  "local_model_alert")))
        out = chat.portfolio_answer(self.factory, "developer")
        self.assertTrue(out["answer"].startswith("Top priority: "), out["answer"])
        self.assertIn("failed 3 runs in a row", out["answer"].split("Coverage:")[0])

    def test_FR_AUM1_AC_15_once_a_failure_is_told_it_is_no_longer_p1(self):
        au.add(self.factory, dict(TOLD, scope={"kind": "project", "projects": [self.loans.pid]}), person=PERSON,
               persona="developer")
        fixes = score.provide(self.factory)
        self.assertFalse([f.id for f in fixes if f.priority == "P1" and f.projects == [self.loans.pid]
                          and f.kind in ("failing_streak", "check_failed")])
        self.assertFalse(chat.portfolio_answer(self.factory, "developer")["answer"].startswith("Top priority"))

    def test_FR_AUM1_AC_15_a_notifier_for_the_ci_check_alone_does_not_tell_of_a_tests_failure(self):
        ci_only = dict(TOLD, name="Automatic checks on GitHub failed",
                       guard={"kind": "field", "key": "check", "equals": "ci"},
                       scope={"kind": "project", "projects": [self.loans.pid]})
        a = au.add(self.factory, ci_only, person=PERSON, persona="developer")
        fixes = by_kind(self.factory)
        self.assertEqual(fixes["failing_streak"].priority, "P1")
        self.assertEqual(fixes["check_failed"].priority, "P1")
        cell = score.cells(self.loans)["failure_to_person"]
        self.assertNotEqual(cell.state, "ok")
        self.assertIn("only the ci check", cell.why)
        self.assertIn(a["id"], cell.why)
        # a notifier for the tests check itself tells of it
        au.add(self.factory, dict(ci_only, guard={"kind": "field", "key": "check", "equals": "tests"}),
               person=PERSON, persona="developer")
        self.assertFalse([k for k, f in by_kind(self.factory).items() if f.priority == "P1"
                          and k in ("failing_streak", "check_failed")])


class FamilyTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        if __import__("shutil").which("git") is None:
            self.skipTest("git is needed for the repository")
        self.p = attached(self.factory, git_repo(self.tmp / "agents", {"README.md": "# Agents\n"}), "Agents")

    def _offered(self) -> dict:
        return {s["id"]: s for s in automation_suggest.scan(self.factory, self.p.pid)["suggestions"]}

    def test_FR_AUM1_AC_15_a_harness_project_is_offered_nightly_evals_with_what_it_needs(self):
        self.assertNotIn("harness_nightly", self._offered())
        self.p.update_meta(profile="harness_engineering")
        s = self._offered()["harness_nightly"]
        self.assertEqual(s["state"], "unavailable")
        self.assertIn("map its test runner on Health", s["why"])
        self.assertEqual(s["draft"]["trigger"], {"kind": "schedule", "daily": "03:30"})
        self.assertEqual(s["draft"]["action"]["kind"], "command")

    def test_FR_AUM1_AC_15_a_failing_ci_is_offered_p1_to_tell_a_person_once_health_measured_it(self):
        self.assertNotIn("ci_failed_notify", self._offered())
        cstore.enable(self.p, "ci", person=PERSON, persona="developer")
        self.assertNotIn("ci_failed_notify", self._offered())               # not measured yet: nothing to tell
        self.assertEqual(automation_suggest_family.facts(self.p), {"ci_measured": False, "ci_verdict": None})
        cstore.record(self.p, "ci", cstore.enabled(self.p)["ci"], {"verdict": "failed", "summary": "CI failed on "
                      "abc1234", "evidence": [], "runs": []}, person=PERSON, persona="developer", via="schedule")
        s = self._offered()["ci_failed_notify"]
        self.assertEqual(s["state"], "offered")
        self.assertEqual(s["draft"]["guard"], {"kind": "field", "key": "check", "equals": "ci"})
        self.assertEqual(s["draft"]["trigger"]["types"], ["check_ran_failed"])
        fix = by_kind(self.factory)["ci_failed_notify"]
        self.assertEqual(fix.priority, "P1")
        self.assertIn("automatic checks on GitHub fail now", fix.evidence["said"])
        self.assertEqual(fix.cause, "automation_gap:failure_to_person")

    def test_FR_AUM1_AC_15_a_named_ci_check_is_guarded_by_its_own_key_and_its_failure_fires_the_notifier(self):
        from kernel import automations_run as arun

        cstore.enable(self.p, "ci:main", person=PERSON, persona="developer")
        cstore.record(self.p, "ci:main", cstore.enabled(self.p)["ci:main"], {"verdict": "failed", "summary": "CI "
                      "failed", "evidence": [], "runs": []}, person=PERSON, persona="developer", via="schedule")
        s = self._offered()["ci_failed_notify"]
        self.assertEqual(s["draft"]["guard"], {"kind": "field", "key": "check", "equals": "ci:main"})
        self.assertEqual(by_kind(self.factory)["ci_failed_notify"].priority, "P1")
        ran = [r for r in self.p.ledger().records() if r["event"]["kind"] == "check_ran"][-1]
        event = arun.event_of(self.p, ran)
        ok, why = arun.guard_holds(self.factory, s["draft"]["guard"], {"event": event, "project": self.p.pid},
                                   self.factory.clock.now())
        self.assertTrue(ok, why)

    def test_FR_AUM1_AC_15_a_harness_project_with_stated_tests_is_offered_its_nightly_evals_and_scan_writes_nothing(
            self):
        from test_copilot import tree

        self.p.update_meta(profile="harness_engineering", console={"commands": {"test": "python -m pytest"}})
        home, folder = tree(self.factory.home), tree(self.tmp / "agents")
        s = self._offered()["harness_nightly"]
        self.assertEqual(s["state"], "offered")
        self.assertNotIn("why", s)
        fix = by_kind(self.factory)["harness_nightly"]
        self.assertEqual((fix.priority, fix.cause), ("P3", "automation_gap:scheduled_tests"))
        self.assertEqual(tree(self.factory.home), home)                 # scanning and ranking write nothing
        self.assertEqual(tree(self.tmp / "agents"), folder)


class SetupGapTest(World):
    tests = fx.TESTS_SETUP

    def test_FR_AUM1_AC_15_a_setup_gap_is_never_p1(self):
        self.assertFalse([f.id for f in score.provide(self.factory) if f.priority == "P1"
                          and f.kind in ("failing_streak", "check_failed")])


if __name__ == "__main__":
    unittest.main()
