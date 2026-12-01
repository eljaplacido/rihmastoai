"""Run and attribution fidelity (FR-RUN1, F6): an automation's run carries its run id, when it started, where it ran
and the ledger range it wrote; who acted names the automation; a check's result carries its cause id, and so does
the incident it opens; and every ledger record reads in one shape that a report can be followed through, to the
commit that fixed it, the CI run on that commit and its release. Nothing already recorded is rewritten."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import automations as au  # noqa: E402
from kernel import automations_run as run  # noqa: E402
from kernel import devtrace, feedback_loop, heal_wiring, incidents, run_events  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

CHANGE = {"kind": "change", "text": "{project} saw {event}: look again"}


class RunCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Loans")

    def automation(self):
        return au.add(self.factory, {"name": "look", "scope": {"kind": "project", "projects": [self.p.pid]},
                                     "trigger": {"kind": "schedule", "daily": "02:00"}, "action": dict(CHANGE)},
                      person="Aino", persona="product_owner")

    def run_now(self, aid):
        run.request_run(self.factory, aid, person="Aino", persona="product_owner", project=self.p.pid)
        return run.tick(self.factory, run.Tools())

    def ran(self, ledger):
        return [r for r in ledger.ledger().records() if r["event"]["kind"] == "automation_ran"]

    def check(self, verdict="failed", **out):
        entry = {"kind": "ci", "config": {}, "every": None, "on_fail": [], "by": {"person": "Aino",
                                                                                   "persona": "developer"}}
        row = {"verdict": verdict, "summary": f"{verdict}: the latest run", "evidence": [], **out}
        return cstore.record(self.p, "ci", entry, row, person="Aino", persona="developer", via="schedule",
                             seconds=12.0)


class AutomationRunTest(RunCase):
    def test_FR_RUN1_AC_1_a_run_carries_its_id_start_machine_and_the_range_it_wrote(self):
        a = self.automation()
        before = len(self.p.ledger().records())
        out = self.run_now(a["id"])
        self.assertEqual(out["results"][0]["ran"][0]["run"], f"{a['id']}-1")
        rec = self.ran(self.p)[-1]
        pl = rec["event"]["payload"]
        self.assertEqual((pl["run"], pl["outcome"]), (f"{a['id']}-1", "done"))
        self.assertTrue(pl["started"] and pl["machine"])
        self.assertEqual(pl["wrote"]["project"], self.p.pid)
        self.assertEqual(pl["wrote"]["from_seq"], before)
        self.assertLess(pl["wrote"]["to_seq"], rec["seq"])           # the run record itself is not in its range
        ev = run_events.normalise(rec, self.p.pid)
        kinds = [w["kind"] for w in run_events.written(self.factory, ev)]
        self.assertIn("card_opened", kinds)
        self.assertNotIn("automation_ran", kinds)
        # the state's last run says its verdict and run id; the next run's number goes on, across a new version
        self.assertEqual(run.state_of(self.factory, a["id"])["last"]["run"], f"{a['id']}-1")
        au.edit(self.factory, a["id"], {"trigger": {"kind": "schedule", "daily": "03:00"}}, person="Aino",
                persona="product_owner")
        self.run_now(a["id"])
        self.assertEqual(self.ran(self.p)[-1]["event"]["payload"]["run"], f"{a['id']}-2")

    def test_FR_RUN1_AC_1_an_automation_that_ran_before_run_ids_goes_on_from_its_runs(self):
        a = self.automation()
        home = factory_project(self.factory)
        for _ in range(3):                                            # three runs recorded before run ids
            home.log("automation_ran", {"id": a["id"], "outcome": "done", "person": "Aino"})
        state = run.state_of(self.factory, a["id"])
        state.pop("count", None)
        run._save(self.factory, a["id"], state)
        self.run_now(a["id"])
        self.assertEqual(self.ran(self.p)[-1]["event"]["payload"]["run"], f"{a['id']}-4")


class WhoActedTest(RunCase):
    def test_FR_RUN1_AC_2_an_automation_run_is_the_automation_s_with_its_owner_as_operator(self):
        who = devtrace.actor("automation_ran", {"id": "AU-003", "run": "AU-003-7", "person": "Aino",
                                                "persona": "product_owner"})
        self.assertEqual(who, {"kind": "automation", "name": "AU-003", "automation": "AU-003", "operator": "Aino",
                               "run": "AU-003-7"})
        suite = devtrace.actor("automation_suite", {"automation": "AU-003", "person": "Aino"})
        self.assertEqual((suite["kind"], suite["name"]), ("automation", "AU-003"))
        started = devtrace.actor("check_ran", {"check": "tests", "person": "Aino", "via": "automation AU-004"})
        self.assertEqual((started["kind"], started["automation"]), ("automation", "AU-004"))
        scheduled = devtrace.actor("check_ran", {"check": "ci", "person": "Aino", "via": "schedule"})
        self.assertEqual((scheduled["kind"], scheduled["name"]), ("automation", "the ci check's schedule"))
        # a person acting on an automation, or running a check by hand, is still that person
        accepted = devtrace.actor("automation_suggestion_accepted", {"automation": "AU-003", "person": "Aino",
                                                                     "persona": "developer"})
        self.assertEqual(accepted["kind"], "person")
        self.assertEqual(devtrace.actor("check_ran", {"check": "ci", "person": "Aino", "via": "person"})["kind"],
                         "person")

    def test_FR_RUN1_AC_2_the_trace_filters_an_automation_s_runs_as_automation(self):
        a = self.automation()
        self.run_now(a["id"])
        items = devtrace.trace(self.p, who="automation")["items"]
        self.assertTrue(any(i["kind"] == "automation_ran" and i["who"]["name"] == a["id"] for i in items), items)
        self.assertIn(f"[{a['id']}-1]", next(i["what"] for i in items if i["kind"] == "automation_ran"))


def _classifier(cause):
    module = types.ModuleType("rihma_test_causes")
    module.classify = lambda project, row: cause if row.get("verdict") == "failed" else None
    module.broken = lambda project, row: {}["no such key"]
    return module


class CauseTest(RunCase):
    def test_FR_RUN1_AC_3_a_check_result_and_its_incident_carry_the_cause_id(self):
        with mock.patch.dict(sys.modules, {"rihma_test_causes": _classifier("ci_failing")}), \
                mock.patch.object(cstore, "CAUSES", ("rihma_test_causes:broken", "rihma_test_causes:classify")):
            row = self.check("failed", commit="abc1234def5678")
            passed = self.check("passed")
        self.assertEqual(row["cause"], "ci_failing")
        self.assertNotIn("cause", passed)
        ran = [r["event"]["payload"] for r in self.p.ledger().of_kind("check_ran")]
        self.assertEqual((ran[0]["cause"], ran[0]["commit"], ran[0]["seconds"]), ("ci_failing", "abc1234def5678",
                                                                                   12.0))
        self.assertTrue(ran[0]["machine"])
        self.assertNotIn("cause", ran[1])
        heal_wiring.sweep(self.factory)        # a real failure's cause: a setup gap opens no incident (FR-HLT1)
        opened = [i for i in incidents.incidents(self.factory, pid=self.p.pid) if i["kind"] == "check_failed"]
        self.assertEqual([i.get("cause") for i in opened], ["ci_failing"])
        said = [r["event"]["payload"] for r in self.p.ledger().of_kind("incident_opened")]
        self.assertEqual(said[-1]["cause"], "ci_failing")

    def test_FR_RUN1_AC_3_without_a_classifier_a_result_names_no_cause(self):
        with mock.patch.object(cstore, "CAUSES", ("kernel.no_such_module:classify",)):
            row = self.check("failed")
        self.assertNotIn("cause", row)
        self.assertEqual(cstore.cause_of(self.p, {"cause": "given_by_the_check"}), "given_by_the_check")


class ShapeTest(RunCase):
    def test_FR_RUN1_AC_4_every_record_reads_in_one_shape_without_rewriting_history(self):
        home = factory_project(self.factory)
        first = len(self.p.ledger().records())
        legacy = {"id": "AU-009", "project": self.p.pid, "trigger": "schedule", "outcome": "done", "verdict": "failed",
                  "person": "Aino", "persona": "developer"}
        home.log("automation_ran", legacy)                # an older run: no run id, no span, no machine
        self.p.log("automation_ran", legacy)
        self.check("passed")
        self.p.log("decision", {"id": "D-0001", "card": "C-0001", "verdict": "approve", "person": "Aino",
                                "persona": "product_owner"})
        raw = self.p.ledger().records()
        every_record = run_events.events(self.p)
        keys = {"id", "ledger", "seq", "kind", "who", "project", "part", "machine", "started", "ended", "outcome",
                "refs", "what"}
        self.assertTrue(all(set(ev) == keys for ev in every_record))
        self.assertEqual(len(every_record), len(raw))
        old, check, decision = every_record[first:]
        self.assertEqual((old["who"]["kind"], old["outcome"], old["machine"], old["started"], old["refs"].get("run")),
                         ("automation", "failed", None, old["ended"], None))
        self.assertEqual((check["outcome"], check["who"]["kind"], check["refs"]["check"]), ("ok", "automation", "ci"))
        self.assertLess(check["started"], check["ended"])              # 12 seconds counted back
        self.assertEqual((decision["outcome"], decision["refs"]["card"], decision["refs"]["decision"]),
                         (None, "C-0001", "D-0001"))
        self.assertEqual(run_events.events(self.p, runs_only=True)[-2:], [old, check])
        # across the home: the factory's copy of a project's run is the same run, once
        every = run_events.across(self.factory, kinds=("automation_ran",))
        self.assertEqual([ev["ledger"] for ev in every], [self.p.pid])
        self.assertEqual(self.p.ledger().records(), raw)                # read, never rewritten

    def test_FR_RUN1_AC_4_outcomes_of_runs_in_words_the_timelines_share(self):
        cases = [("automation_ran", {"outcome": "refused"}, "refused"), ("automation_ran", {"outcome": "would"}, "would"),
                 ("automation_ran", {"outcome": "done", "verdict": "not measured"}, "not_measured"),
                 ("cell_ran", {"code": 0}, "ok"), ("cell_ran", {"escalated": True}, "escalated"),
                 ("gate", {"verdict": "rejected"}, "failed"), ("release_failed", {}, "failed"),
                 ("card_opened", {}, None)]
        for kind, pl, want in cases:
            self.assertEqual(run_events.outcome_of(kind, pl), want, (kind, pl))
            self.assertTrue(want is None or want in run_events.OUTCOMES)


class FollowTest(RunCase):
    def test_FR_RUN1_AC_5_a_report_is_followed_to_its_fix_the_ci_run_and_the_release(self):
        item = feedback_loop.report(self.factory, words="the map shows nothing", person="Aino",
                                    persona="developer")
        sha = "0123456789abcdef0123456789abcdef01234567"
        with mock.patch.object(feedback_loop, "live_here", return_value=None):
            feedback_loop.update(self.factory, item["id"], state="fixed", by="claude-code", commit=sha[:12],
                                 summary="the map reads every part")
        self.check("passed", commit=sha)
        self.p.log("release_started", {"revision": sha, "maturity": "demo"})
        self.p.log("release_started", {"revision": "f" * 40, "maturity": "demo"})        # another commit's
        found = run_events.follow(self.factory, item["id"])
        self.assertEqual([ev["kind"] for ev in found],
                         ["feedback_reported", "feedback_state", "check_ran", "release_started"])
        self.assertEqual(found[2]["refs"]["commit"], sha)
        self.assertEqual(run_events.follow(self.factory, "FB-9999"), [])


if __name__ == "__main__":
    unittest.main()
