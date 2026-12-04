"""A check's incident follows its latest run, and Health, Automations, Insights and Ask read one state per check
(FR-HLT1-AC-9, FR-HLT1-AC-10, with FR-HEAL1-AC-9 and FR-REV1-AC-8).

What a sweep of a real home found (2026-12-01): checks that could not measure (no code yet, the GitHub project not
known, tests started from the wrong folder) had opened incidents classified as project bugs, stayed open after
re-runs, and Ask called them failing; re-running a check opened a second incident beside the first; an archived
project's incidents were counted on Home; the Review said "An incident opened on release ? in ?". Each is kept
fixed here, on generic fixtures.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_fakes import PERSON  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import automation_map, health_causes, health_chat, heal_wiring, immune, project_archive  # noqa: E402
from kernel import incidents as inc  # noqa: E402
from kernel.checks import health as chealth  # noqa: E402
from kernel.checks import recommend  # noqa: E402
from kernel.checks import result  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.review_ledger import Pass  # noqa: E402
from kernel.store import read_json, write_json  # noqa: E402

NOT_READ = "not measured: gh could not say the repository's default branch"


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        self.p.update_meta(attached={"repo": str(self.tmp / "shop")})          # it has code: every check applies
        for key in ("ci", "secrets", "dependencies"):
            cstore.enable(self.p, key, person=PERSON, persona="developer")

    def ran(self, key, verdict, summary, **more):
        """A run of ``key`` recorded as the check's own run records it."""
        out = result(verdict, summary, [], **more)
        return cstore.record(self.p, key, cstore.enabled(self.p)[key], out, person=PERSON, persona="developer",
                             via="person")

    def open_check_incidents(self, key=None):
        return [i for i in inc.incidents(self.factory, pid=self.p.pid) if i["state"] not in inc.DONE
                and (key is None or i["where"] == f"check:{key}")]


class IncidentsFollowTheLatestRunTest(Case):
    def test_FR_HLT1_AC_9_a_setup_gap_opened_under_the_old_rule_is_explained_as_one_and_closed_on_the_sweep(self):
        # what the old rule left: a result written before runs logged their cause, and its incident
        self.p.write("checks/results.json", {"ci": [{"verdict": "not measured", "summary": NOT_READ, "evidence": [],
                                                     "check": "ci", "kind": "ci", "at": self.factory.clock.stamp()}]})
        old = inc.open_incident(self.factory, kind="check_failed", where="check:ci", message="not measured: " + NOT_READ,
                                project=self.p.pid, by="the ledger sweep")
        cls = immune.classify(old)
        self.assertNotEqual(cls["classification"], "project bug")               # never "the project did not pass it"
        self.assertTrue(cls["not_measured"])
        heal_wiring.sweep(self.factory)
        closed = inc.get(self.factory, old["id"])
        self.assertEqual(closed["state"], "fixed")
        self.assertTrue(closed["resolution"]["by_rule"])
        self.assertIn("Automatic checks not read: the GitHub project was not known (setup gap)",
                      closed["resolution"]["how"]["text"])
        self.assertEqual(closed["history"][-1]["event"], "incident_closed")
        self.assertEqual(self.p.ledger().of_kind("incident_closed")[-1]["event"]["payload"]["id"], old["id"])
        self.assertEqual(immune.learned_list(self.factory), [])                 # no one acted: nothing is learned
        # a setup gap run now opens none, with the class name and the verdict said once
        self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        self.assertEqual(heal_wiring.sweep(self.factory), [])
        self.assertEqual(self.open_check_incidents(), [])
        where, said = heal_wiring._message("check_ran", {"check": "ci", "verdict": "not measured", "summary": NOT_READ})
        self.assertEqual((where, said), ("check:ci", NOT_READ))

    def test_FR_HLT1_AC_9_a_rerun_counts_on_the_one_open_incident_of_its_check_and_a_pass_closes_it_at_once(self):
        self.ran("secrets", "failed", "9 secret finding(s) in the workspace", cause="secrets_look")
        heal_wiring.sweep(self.factory)
        first = self.open_check_incidents("secrets")
        self.assertEqual(len(first), 1)
        self.ran("secrets", "failed", "6 need a look, 3 judged not secret", cause="secrets_look")
        heal_wiring.sweep(self.factory)
        now = self.open_check_incidents("secrets")
        self.assertEqual([i["id"] for i in now], [first[0]["id"]])               # never a second beside it
        self.assertEqual(now[0]["count"], 2)
        self.assertIn("6 need a look", now[0]["message"])                        # it says the latest run
        self.assertIn("6 need a look", now[0]["summary"])
        # an older duplicate (as the old fingerprint left them) is closed as taken over by the newer
        dup = inc._new_doc(self.factory, {"fingerprint": "fp-old", "kind": "check_failed", "where": "check:secrets",
                                          "error_class": "", "message": "failed: 9 secret finding(s)",
                                          "project": self.p.pid, "opened": "2026-01-01T00:00:00Z",
                                          "last_seen": "2026-01-01T00:00:00Z", "by": "the ledger sweep"})
        self.assertEqual(len(self.open_check_incidents("secrets")), 2)
        heal_wiring.sweep(self.factory)
        left = self.open_check_incidents("secrets")
        self.assertEqual(len(left), 1)
        self.assertEqual(inc.get(self.factory, min(dup["id"], first[0]["id"]))["state"], "fixed")
        # a run that passes closes the check's incident as it is recorded, before any sweep
        out = self.ran("secrets", "passed", "no secret found")
        self.assertEqual(out["incidents_closed"], [left[0]["id"]])
        self.assertEqual(self.open_check_incidents(), [])


class NotMeasuredIsNeverPassedTest(Case):
    def test_FR_HLT1_AC_9_a_real_failures_incident_stays_open_while_its_check_cannot_measure(self):
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        heal_wiring.sweep(self.factory)
        [real] = self.open_check_incidents("ci")
        # GitHub cannot be read for a while: the failure is not known to be gone, so its incident stays open
        out = self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        self.assertNotIn("incidents_closed", out)
        heal_wiring.sweep(self.factory)
        self.assertEqual([i["id"] for i in self.open_check_incidents("ci")], [real["id"]])
        # a pass closes it, and that close is a fix: Insights' time to resolve counts it
        self.ran("ci", "passed", "ci on main: success (gh run list)")
        fixed = inc.get(self.factory, real["id"])
        self.assertEqual((fixed["state"], fixed["resolution"]["fixed"]), ("fixed", True))
        self.assertEqual(fixed["resolution"]["how"]["label"], "Closed: the check passes now")

    def test_FR_HEAL1_AC_9_a_setup_gap_closed_by_rule_is_no_fix_in_the_time_to_resolve_and_nothing_is_learned(self):
        from kernel.insights.base import Scope

        old = inc.open_incident(self.factory, kind="check_failed", where="check:ci", message="not measured: " + NOT_READ,
                                project=self.p.pid, by="the ledger sweep")
        # as the old rule wrote it: classed and said as the project failing
        path = inc._path(self.factory, old["id"])
        write_json(path, read_json(path, None) | {"class": "check_failed", "summary": "A check on Health failed."})
        self.factory.clock.advance(minutes=90)
        self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        gone = inc.get(self.factory, old["id"])
        self.assertEqual((gone["state"], gone["resolution"]["fixed"]), ("fixed", False))
        self.assertEqual(gone["resolution"]["how"]["label"], "Closed: no failure to fix")
        self.assertTrue(gone["summary"].startswith("A check on Health could not measure (check:ci)"), gone["summary"])
        scope = Scope(self.factory, pid=self.p.pid)
        self.assertEqual(heal_wiring._resolve_hours(scope, inc.incidents(self.factory, pid=self.p.pid)), [])
        self.assertEqual(inc.mark_learned(self.factory, old["fingerprint"], "R-1"), [])   # no one acted on it


class OneStatePerCheckTest(Case):
    def test_FR_HLT1_AC_10_ask_offers_only_the_checks_that_can_be_enabled_and_says_why_the_others_wait(self):
        bare = self.factory.new_project("Notes", mode="mixed", maturity="demo")     # no code yet
        said = health_chat._checks(bare)["answer"]
        self.assertNotIn("Next step: enable", said)                              # Health offers no Enable there
        self.assertIn("Waiting: ", said)
        self.assertIn("Next step: attach its code first.", said)
        self.p.update_meta(profile="web_service")
        said = health_chat._checks(self.p)["answer"]
        self.assertIn("HTTP probe (needs the address it should call", said)
        self.assertNotIn("Not on yet: Test suite, HTTP probe", said)
        self.assertIn("Next step: enable", said)


    def test_FR_HLT1_AC_10_health_counts_a_setup_gap_as_not_measured_and_ask_never_calls_it_failing(self):
        self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        self.ran("secrets", "failed", "11 secret finding(s) in the workspace")          # counted before weighing
        self.ran("dependencies", "passed", "no known vulnerability")
        h = chealth.project_health(self.p)
        self.assertEqual((h["counts"]["failed"], h["counts"]["not measured"], h["counts"]["passed"]), (0, 2, 1))
        self.assertEqual(h["failing"], [])
        self.assertEqual(h["line"], "2 checks not measured: CI/CD status, Secret scan")
        self.assertIsNone(chealth.next_action(self.p))
        by = {r["check"]: r for r in h["checks"]}
        self.assertEqual((by["secrets"]["state"], by["secrets"]["standing"]), ("failed", "not measured"))
        # Automations and Insights read the same state from the same rows
        rows = {r["check"]: r for r in automation_map.project_items(self.p)["checks"]}
        self.assertEqual(rows[f"secrets"]["health"], "not_measured")
        self.assertEqual(health_causes.check_row(self.p, "secrets", cstore.enabled(self.p)["secrets"])["state"],
                         "not_measured")
        for q in ("is this healthy?", "what's broken here?"):
            said = health_chat.answer(self.factory, q, self.p, "business_owner")["answer"]
            self.assertNotIn("not healthy", said, q)
            self.assertNotIn("Failing", said, q)
            self.assertIn("Not measured yet (setup gaps, not failures)", said, q)
            self.assertIn("Automatic checks not read", said, q)
        # a real failure is said as one, with the setup gaps apart
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        h = chealth.project_health(self.p)
        self.assertEqual((h["line"], h["failing"]), ("1 check failing: CI/CD status", ["CI/CD status"]))
        said = health_chat.answer(self.factory, "is this healthy?", self.p, "business_owner")["answer"]
        self.assertIn("is not healthy", said)
        self.assertIn("Failing: CI/CD status failed", said)
        self.assertIn("Not measured (setup gaps, not failures): Secret scan", said)

    def test_FR_HLT1_AC_10_a_refusal_is_said_in_its_own_words_and_checks_that_cannot_run_yet_say_why(self):
        bare = self.factory.new_project("Notes", mode="mixed", maturity="demo")     # no code yet
        cstore.enable(bare, "secrets", person=PERSON, persona="developer")
        out = cstore.run(bare, "secrets", person=PERSON, persona="developer")
        self.assertEqual(out["verdict"], "not measured")
        self.assertIn("has no code yet", out["summary"])
        self.assertNotIn("Refused", out["summary"])                              # never an exception's class name
        self.assertEqual(out["summary"].count("not measured"), 1)
        rec = recommend.for_project(bare, cstore.enabled(bare))
        self.assertEqual(rec["ready"], [])                                       # nothing can run without code
        self.assertEqual({w["kind"] for w in rec["waiting"]}, set(rec["missing"]))
        self.assertIn("no code yet", rec["waiting"][0]["why"])
        self.p.update_meta(profile="web_service")
        rec = recommend.for_project(self.p, cstore.enabled(self.p))
        self.assertIn("tests", rec["ready"])
        self.assertNotIn("probe", rec["ready"])                                  # it needs an address a person gives
        probe = next(w for w in rec["waiting"] if w["kind"] == "probe")
        self.assertEqual(probe["why"], "needs the address it should call: set it in Enable a check")


class ArchivedAndReviewTest(Case):
    def test_FR_HEAL1_AC_9_an_archived_projects_incidents_are_left_out_of_every_list_and_count(self):
        other = self.factory.new_project("Old copy", mode="mixed", maturity="demo")
        mine = inc.open_incident(self.factory, kind="report", where="overview", message="it looks wrong",
                                 project=self.p.pid)
        gone = inc.open_incident(self.factory, kind="report", where="overview", message="it looks off too",
                                 project=other.pid)
        self.assertEqual(inc.counts(inc.incidents(self.factory))["open"], 2)
        project_archive.archive(self.factory, other.pid, person=PERSON, persona="business_owner", reason="a copy")
        self.assertEqual([i["id"] for i in inc.incidents(self.factory)], [mine["id"]])
        self.assertEqual(inc.counts(inc.incidents(self.factory))["open"], 1)
        self.assertEqual([i["id"] for i in inc.incidents(self.factory, pid=other.pid)], [gone["id"]])   # by name
        self.assertNotIn(gone["id"], json.dumps(heal_wiring.snapshot_part(self.factory, None)))

    def test_FR_REV1_AC_8_an_incident_rihmasto_opened_names_itself_and_links_to_it_in_the_review(self):
        start = self.factory.clock.stamp()
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        self.ran("secrets", "failed", "11 secret finding(s) in the workspace", cause="secrets_unjudged")
        heal_wiring.sweep(self.factory)
        self.factory.clock.advance(minutes=1)
        items = Pass(self.p, start, self.factory.clock.stamp(), person="", autopilots={}, diffs=False).run()
        opened = [i for i in items if i["kind"] == "incident_opened"]
        self.assertEqual(len(opened), 1)
        iid = self.open_check_incidents("ci")[0]["id"]
        self.assertTrue(opened[0]["title"].startswith(f"{iid} opened: A check on Health failed (check:ci): "),
                        opened[0]["title"])
        self.assertNotIn("?", opened[0]["title"])
        self.assertEqual(opened[0]["links"][0]["href"], f"#/p/{self.p.pid}/incidents/{iid}")
        checks = [i["title"] for i in items if i["kind"] == "check_ran"]
        self.assertEqual(checks, ["Check ci failed: ci on main: failure (gh run list)"])   # a setup gap is not


class NumberedAsShownTest(Case):
    def test_FR_FIX1_AC_4_a_lens_list_of_some_areas_fixes_is_numbered_one_two_three_as_shown(self):
        from kernel import insights_lens

        def fix(n, area):
            return {"id": f"{area}.f{n}", "title": f"Fix {n}", "area": area, "rank": n, "priority": "P2",
                    "impact": "a gap", "projects": [self.p.pid], "evidence": {"said": "seen"}}
        ctx = insights_lens.Ctx(self.factory, self.p, "developer")
        ctx.__dict__["fixes"] = [fix(1, "health"), fix(2, "context"), fix(3, "health"), fix(4, "govern"),
                                 fix(5, "health")]                      # one ranking across every area
        rows = insights_lens.q_needle(ctx)["rows"]
        self.assertEqual([r["label"] for r in rows], ["1. Fix 1", "2. Fix 3", "3. Fix 5"])


class SaidOnceTest(Case):
    def test_FR_HLT1_AC_15_an_incident_stored_with_a_doubled_verdict_reads_it_once_and_is_never_rewritten(self):
        doubled = "not measured: not measured: gh could not say the repository's default branch"
        doc = inc.open_incident(self.factory, kind="check_failed", where="check:ci", message=doubled,
                                project=self.p.pid, by="Health")
        path = inc._dir(self.factory) / f"{doc['id']}.json"
        old = read_json(path)
        old.update(state="fixed", message=doubled, summary="A check on Health could not measure (check:ci): " + doubled)
        write_json(path, old)                                   # as an incident opened before the fix kept it
        before = path.read_bytes()
        for got in (inc.get(self.factory, doc["id"]), inc.incidents(self.factory, pid=self.p.pid)[0]):
            self.assertEqual(got["message"], "not measured: gh could not say the repository's default branch")
            self.assertEqual(got["summary"], "A check on Health could not measure (check:ci): not measured: gh could "
                                             "not say the repository's default branch")
        self.assertEqual(path.read_bytes(), before)             # read-time only: history is never rewritten
        for verdict in ("failed", "needs a look"):
            self.assertEqual(inc._said_once({"message": f"{verdict}: {verdict}: x"})["message"], f"{verdict}: x")


if __name__ == "__main__":
    unittest.main()
