"""FR-AUM1: what runs by itself and where, each run traced, the coverage now against what it should be, Rihma's
suggestions ranked by evidence (never Health's own fixes), audit or apply per project, Ask Rihma's answers and the
cockpit's routes. The browser walk is tests/test_ui_automation_map.py; the fixture is tests/automation_fixture.py."""

import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import automation_fixture as fx  # noqa: E402
from console_fakes import PERSON  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import automation_chat as chat  # noqa: E402
from kernel import automation_map as amap  # noqa: E402
from kernel import automation_mode as mode  # noqa: E402
from kernel import automation_runs as aruns  # noqa: E402
from kernel import automation_score as score  # noqa: E402
from kernel import automation_trace as trace  # noqa: E402
from kernel import automations_run as arun  # noqa: E402
from kernel import fixes as kfixes  # noqa: E402
from kernel import scorecard  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


def needs_git(case: unittest.TestCase) -> None:
    if shutil.which("git") is None:
        case.skipTest("git is needed for the fixture's repository")


class World(FactoryTestCase):
    tests = fx.TESTS_FAILED

    def setUp(self):
        super().setUp()
        needs_git(self)
        amap.clear_cache()
        self.w = fx.world(self.factory, self.tmp, tests=self.tests)
        self.loans, self.rooms = self.w["loans"], self.w["rooms"]


class MapTest(World):
    def test_FR_AUM1_AC_1_every_thing_that_runs_by_itself_is_placed_where_it_runs_with_what_it_reads(self):
        v = amap.view(self.factory)
        kinds = {it["id"]: it["kind"] for it in v["items"]}
        lp = self.loans.pid
        self.assertEqual(kinds["AU-001"], "automation")
        self.assertEqual(kinds[f"{lp}:secrets"], "check")
        self.assertEqual(kinds[f"{lp}:ci:.github/workflows/ci.yml"], "ci")
        self.assertEqual(kinds[f"{lp}:hook:main:pre-commit"], "hook")
        by = {it["id"]: it for it in v["items"]}
        ci, nightly = by[f"{lp}:ci:.github/workflows/ci.yml"], by[f"{lp}:ci:.github/workflows/nightly.yml"]
        self.assertEqual((ci["place"], ci["trigger"]["kind"]), ("github", "push_pr"))
        self.assertEqual((nightly["place"], nightly["trigger"]["kind"]), ("m:build-pc", "by_hand"))   # by its label
        self.assertEqual(by["AU-001"]["reads"][0]["words"], "GitHub example/loans")
        self.assertEqual(by["AU-001"]["origin"]["via"], "builder")
        self.assertIn("set up by " + PERSON, by["AU-001"]["origin_said"])
        self.assertEqual(by[f"{lp}:hook:main:pre-commit"]["health"], "unknown")   # nothing records a hook's runs
        bands = {b["key"]: b for b in v["bands"]}
        self.assertEqual(bands["m:build-server"]["items"], [])
        self.assertEqual(bands["m:build-server"]["reads"], [self.rooms.pid])
        self.assertIn("Nothing runs on build-server; 1 project(s) are read from it over ssh",
                      bands["m:build-server"]["note"])
        self.assertIn("this", bands)
        self.assertEqual(v["kpis"]["kinds"], {"automation": 1, "check": 2, "ci": 2, "hook": 1})
        self.assertTrue(v["kpis"]["said"].startswith("1 automation, 2 checks on a schedule, 2 CI workflows"))
        # an unlabelled self-hosted runner is its own band, saying how to place it
        self.factory.project(lp)
        from kernel import machines

        machines.remove(self.factory, "build-pc", person=PERSON, persona="developer")
        amap.clear_cache()
        bands = {b["key"]: b for b in amap.view(self.factory)["bands"]}
        self.assertIn("No machine in your list has the runner label build-box", bands["runner:build-box"]["note"])
        # one project: only what reaches it
        mine = amap.view(self.factory, self.rooms)
        self.assertEqual(mine["items"], [])


class RunsTest(World):
    def test_FR_AUM1_AC_2_runs_over_time_with_their_expected_runs_and_one_run_traced_to_what_it_changed(self):
        r = aruns.runs(self.factory, self.loans)
        lanes = {lane["key"]: lane for lane in r["lanes"]}
        auto = lanes[f"AU-001@{self.loans.pid}"]
        self.assertEqual([m["run"] for m in auto["marks"]], [self.w["run"]])
        tests = lanes[f"{self.loans.pid}:tests"]
        self.assertEqual(tests["tail"], "every 1d: 3 runs, 3 failed")
        secrets = lanes[f"{self.loans.pid}:secrets"]
        self.assertEqual(sum(1 for s in secrets["slots"] if s["missed"]), 2)        # daily, quiet for two days
        self.assertIn("2 missed", secrets["tail"])
        across = aruns.runs(self.factory)
        self.assertEqual({lane["project"] for lane in across["lanes"]}, {self.loans.pid, self.rooms.pid})
        t = trace.trace(self.factory, self.w["run"])
        said = " | ".join(s["text"] for s in t["steps"])
        self.assertIn("Why it exists: set up by", said)
        self.assertIn("the record material_added #", said)
        self.assertIn("Acted as " + PERSON + " (Developer)", said)     # the persona in words
        self.assertIn("Changed 2 record(s): card_opened, change_submitted", said)
        self.assertIn("Told: C-0001 opened", said)
        self.assertEqual([c["kind"] for c in t["changed"]], ["card_opened", "change_submitted"])
        self.assertFalse(t["approximate"])
        self.assertTrue(all(s["href"].startswith(f"#/p/{self.loans.pid}/ledger?seq=") for s in t["steps"]
                            if s["icon"] == "layers"))
        # a check's run: Health's cause names the next step
        run = tests["marks"][-1]["run"]
        t = trace.trace(self.factory, run)
        self.assertEqual(t["kind"], "check_ran")
        self.assertIn("The check failed", t["steps"][-1]["text"])
        self.assertIn("FAILED tests/test_loans.py", " ".join(s["text"] for s in t["steps"]))
        # a run recorded before run ids: what was stamped while it ran, said to be approximate
        self.loans.log("upstream_synced", {"from": "a", "to": "b"})
        self.loans.log("automation_ran", {"id": "AU-001", "trigger": "event", "outcome": "done", "person": PERSON,
                                          "persona": "developer", "project": self.loans.pid})
        seq = self.loans.ledger().records()[-1]["seq"]
        t = trace.trace(self.factory, f"{self.loans.pid}:L-{seq}")
        self.assertTrue(t["approximate"])
        self.assertIn("upstream_synced", [c["kind"] for c in t["changed"]])
        with self.assertRaises(KeyError):
            trace.trace(self.factory, "AU-001-99")


class CoverageTest(World):
    def test_FR_AUM1_AC_3_every_project_now_against_what_it_should_run_and_health_owns_its_checks(self):
        g = scorecard.grid(self.factory, "automations")
        rows = {r["project"]: r["cells"] for r in g["rows"]}
        self.assertEqual(set(rows), {self.loans.pid, self.rooms.pid})                # populated for every project
        loans = rows[self.loans.pid]
        self.assertEqual(loans["secret_scan"]["state"], "ok")                       # Health's state
        self.assertEqual(loans["scheduled_tests"]["state"], "failing")
        self.assertEqual((loans["own_ci"]["state"], loans["own_ci"]["fix"]), ("gap", "health.enable.ci"))   # Health's fix
        self.assertEqual(loans["tests_on_commit"]["state"], "unavailable")          # what it needs, said
        self.assertIn("map the project's own test runner", loans["tests_on_commit"]["why"])
        self.assertEqual(loans["failure_to_person"]["state"], "suggested")
        self.assertTrue(loans["failure_to_person"]["fix"].startswith("automations."))
        self.assertTrue(all(c["state"] == "na" and c["why"] for c in rows[self.rooms.pid].values()))
        fixes = score.provide(self.factory)
        ids = {f.id for f in fixes}
        self.assertIn("automations.failing_streak", ids)                            # a real failure that keeps coming
        self.assertFalse(ids & {"automations.ci_fix", "automations.secrets_triage"})   # Health owns those
        streak = next(f for f in fixes if f.id == "automations.failing_streak")
        self.assertEqual((streak.op, streak.priority, streak.projects), ("accept_suggestion", "P1", [self.loans.pid]))
        # P1: it fails for a real reason and no automation tells anyone (FR-AUM1-AC-15)
        told = next(f for f in fixes if f.id == "automations.check_failed")
        self.assertIn("1 check(s) failing for a real reason (Health)", told.evidence["said"])


class SetupCauseTest(World):
    tests = fx.TESTS_SETUP

    def test_FR_AUM1_AC_3_a_failure_health_calls_a_setup_gap_is_never_a_streak_to_tell_anyone_about(self):
        ids = {f.id for f in score.provide(self.factory)}
        self.assertNotIn("automations.failing_streak", ids)
        cell = score.cells(self.loans)["scheduled_tests"]
        self.assertEqual(cell.state, "not_measured")                                 # Health: not a failure


class ModeTest(World):
    def test_FR_AUM1_AC_4_audit_only_records_what_an_automation_would_do_and_changes_nothing(self):
        self.assertEqual(mode.mode(self.loans), "apply")
        out = mode.set_mode(self.loans, "audit", person=PERSON, persona="developer")
        self.assertEqual(out["mode"], "audit")
        self.assertEqual(self.loans.ledger().of_kind("automation_mode_set")[-1]["event"]["payload"]["mode"], "audit")
        before = len(Canon(self.loans).cards(kind="change"))
        self.loans.log("material_added", {"name": "more.md"})
        arun.tick(self.factory, arun.Tools())
        ran = factory_project(self.factory).ledger().of_kind("automation_ran")[-1]["event"]["payload"]
        self.assertEqual((ran["outcome"], ran["dry_run"]), ("would", True))
        self.assertEqual(len(Canon(self.loans).cards(kind="change")), before)        # nothing changed there
        with self.assertRaises(ValueError):
            mode.set_mode(self.loans, "sometimes", person=PERSON, persona="developer")


class ChatTest(World):
    def test_FR_AUM1_AC_5_ask_rihma_answers_what_runs_where_traces_a_run_and_ranks_what_to_set_up(self):
        a = chat.answer(self.factory, "what runs on build-server?", None, "developer")
        self.assertIn("Nothing runs on build-server", a["answer"])
        a = chat.answer(self.factory, "what runs where?", None, "developer")
        self.assertIn("This PC", a["answer"])
        self.assertIn("GitHub Actions", a["answer"])
        a = chat.answer(self.factory, f"trace {self.w['run']}", None, "developer")
        self.assertIn("Outcome: done", a["answer"])
        self.assertEqual(a["navigate"]["route"], f"#/p/{self.loans.pid}/automations?run={self.w['run']}")
        a = chat.answer(self.factory, "why did AU-001 run?", None, "developer")
        self.assertIn(self.w["run"], a["answer"])
        a = chat.answer(self.factory, "what should I automate?", None, "business_owner")
        self.assertIn("Coverage: 2 projects", a["answer"])
        self.assertEqual(a["propose"][0]["args"]["op"], "apply_fixes")
        a = chat.answer(self.factory, "did the automations miss a run this week?", None, "operations")
        self.assertIn("Missed an expected run", a["answer"])
        a = chat.answer(self.factory, "only audit the automations on Loans", None, "developer")
        self.assertEqual(a["propose"][0]["args"]["op"], "set_automation_mode")
        self.assertEqual(a["propose"][0]["args"]["mode"], "audit")
        self.assertIsNone(chat.answer(self.factory, "how do I archive a project?", None, "developer"))


class RoutesTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        needs_git(self)
        amap.clear_cache()
        self.w = fx.world(self.factory, self.tmp)

    def body(self, **extra):
        return {"person": PERSON, "persona": "developer", **extra}

    def test_FR_AUM1_AC_6_the_cockpit_serves_the_map_the_runs_a_trace_the_mode_and_applies_a_suggestion(self):
        pid = self.w["loans"].pid
        status, out, _ = self.call("GET", "/api/automations/map")
        self.assertEqual(status, 200)
        self.assertTrue(out["bands"][0]["scheduler"] is not None)
        self.assertEqual(out["kpis"]["kinds"]["ci"], 2)
        status, out, _ = self.call("GET", f"/api/automations/runs?project={pid}&days=7")
        self.assertEqual((status, out["days"]), (200, 7))
        status, out, _ = self.call("GET", f"/api/automations/trace?run={self.w['run']}")
        self.assertEqual((status, out["run"]), (200, self.w["run"]))
        status, out, _ = self.call("GET", "/api/automations/trace")
        self.assertEqual((status, out["run"]), (200, self.w["run"]))                 # the latest, when none is named
        status, out, _ = self.call("GET", f"/api/automations/trace?run={pid}:L-1")
        self.assertEqual((status, out["kind"]), (200, "record"))                      # a record that is no run: itself
        self.assertEqual(out["record"]["seq"], 1)
        status, out, _ = self.call("GET", f"/api/automations/trace?run={pid}:L-99999")
        self.assertEqual(status, 404)
        status, out, _ = self.call("PUT", f"/api/projects/{pid}/automations/mode", self.body(mode="audit"))
        self.assertEqual((status, out["mode"]["mode"]), (200, "audit"))
        status, out, _ = self.call("PUT", f"/api/projects/{pid}/automations/mode", self.body(mode="never"))
        self.assertEqual(status, 400)
        status, out, _ = self.call("PUT", f"/api/projects/{pid}/automations/mode", self.body(mode="apply",
                                                                                            persona="compliance"))
        self.assertEqual(status, 403)                         # only the personas its NEEDS names may choose (review)
        status, out, _ = self.call("POST", "/api/fixes/apply", self.body(fixes=["automations.failing_streak"]))
        self.assertEqual((status, len(out["applied"])), (200, 1), out)
        cell = score.cells(self.w["loans"])["failure_to_person"]
        self.assertEqual(cell.state, "ok")                                           # now covered, waiting
        self.assertIn("waiting", cell.label)
        self.assertTrue(kfixes.areas())

    def test_FR_AUM1_AC_6_the_cockpit_pauses_and_resumes_a_scheduled_check_signed(self):
        pid = self.w["loans"].pid
        status, out, _ = self.call("POST", f"/api/projects/{pid}/checks/secrets/pause", self.body(reason="for now"))
        self.assertEqual((status, out["paused"]["paused"]["why"]), (200, "for now"), out)
        row = next(r for r in out["health"]["checks"] if r["check"] == "secrets")
        self.assertEqual(row["paused"]["person"], PERSON)
        status, out, _ = self.call("GET", f"/api/projects/{pid}/checks")
        self.assertTrue(next(r for r in out["checks"] if r["check"] == "secrets")["paused"])
        status, out, _ = self.call("GET", "/api/automations/map")
        self.assertEqual({i["id"]: i for i in out["items"]}[f"{pid}:secrets"]["health"], "paused")
        status, out, _ = self.call("POST", f"/api/projects/{pid}/checks/secrets/pause", self.body())
        self.assertEqual(status, 400)                                          # already paused
        status, out, _ = self.call("POST", f"/api/projects/{pid}/checks/secrets/resume", self.body(persona="end_user"))
        self.assertEqual(status, 403)
        status, out, _ = self.call("POST", f"/api/projects/{pid}/checks/secrets/resume", self.body())
        self.assertEqual((status, out["resumed"]["every"]), (200, "1d"), out)
        self.assertIsNone(next(r for r in out["health"]["checks"] if r["check"] == "secrets")["paused"])


class ReviewTest(World):
    """What an adversarial review on a copy of a real home found (2026-12-01), each kept fixed."""

    def test_FR_AUM1_AC_1_a_workflow_of_the_same_name_in_two_folders_is_two_items_each_its_own(self):
        from kernel import project_parts

        part = fx.git_repo(self.tmp / "tools", {"README.md": "# tools\n", ".github/workflows/ci.yml": fx.CI})
        project_parts.add(self.loans, str(part), label="tools", person=PERSON, persona="developer")
        amap.clear_cache()
        rows = [it for it in amap.items(self.factory, self.loans)["items"] if it["kind"] == "ci"]
        ids = [it["id"] for it in rows]
        self.assertEqual(len(ids), len(set(ids)), ids)                  # one id was shared, so a pill opened another
        by = {it["id"]: it for it in rows}
        lp = self.loans.pid
        self.assertEqual(by[f"{lp}:ci:tools:.github/workflows/ci.yml"]["name"], "CI (tools)")
        ci = by[f"{lp}:ci:.github/workflows/ci.yml"]
        self.assertEqual(ci["trigger"]["words"], "a push, a pull request")        # GitHub's names in plain words
        self.assertEqual(ci["trigger"]["events"], ["push", "pull_request"])

    def test_FR_AUM1_AC_1_each_ci_workflow_takes_its_own_runs_and_one_with_none_read_says_so(self):
        lp = self.loans.pid
        cstore.enable(self.loans, "ci", person=PERSON, persona="developer")
        runs = [{"name": "CI", "workflow": "CI", "status": "completed", "conclusion": "failure", "commit": "c0ffee",
                 "at": "2026-11-07T19:22:15Z", "url": "https://example.invalid/runs/2"},
                {"name": "CI", "workflow": "CI", "status": "completed", "conclusion": "success", "commit": "b0b0b0",
                 "at": "2026-11-06T19:22:15Z", "url": "https://example.invalid/runs/1"}]
        cstore.record(self.loans, "ci", cstore.enabled(self.loans)["ci"],
                      {"verdict": "failed", "summary": "CI on main: failure (gh run list)", "evidence": [],
                       "cause": "ci_failing", "runs": runs}, person=PERSON, persona="developer", via="person")
        amap.clear_cache()
        v = amap.view(self.factory, self.loans)
        by = {it["id"]: it for it in v["items"]}
        ci, nightly = by[f"{lp}:ci:.github/workflows/ci.yml"], by[f"{lp}:ci:.github/workflows/nightly.yml"]
        self.assertEqual((ci["health"], ci["last"]["verdict"]), ("failing", "failed"))
        self.assertEqual(ci["last"]["summary"], "CI: failure (c0ffee)")
        self.assertEqual(nightly["health"], "unknown")                   # by hand only: never the CI's verdict
        self.assertIsNone(nightly["last"])
        self.assertIn("no run of this workflow among the 2 latest runs", nightly["why_unknown"])
        failing = [it["id"] for it in v["items"] if it["health"] == "failing"]
        self.assertNotIn(nightly["id"], failing)
        self.assertEqual(v["kpis"]["health"]["failing"], len(failing))

    def test_FR_AUM1_AC_1_an_automation_whose_project_was_archived_needs_a_look_and_never_reads_waiting(self):
        from kernel import automations as au
        from kernel import project_archive

        a = au.add(self.factory, dict(fx.AUTOMATION, name="Rooms: look again",
                                      scope={"kind": "project", "projects": [self.rooms.pid]}),
                   person=PERSON, persona="developer")
        project_archive.archive(self.factory, self.rooms.pid, person=PERSON, persona="business_owner",
                                reason="merged into Loans")
        amap.clear_cache()
        v = amap.view(self.factory)
        it = next(x for x in v["items"] if x["id"] == a["id"])
        self.assertEqual(it["health"], "look")
        self.assertIn("Rooms (archived on", it["orphan"])
        self.assertIsNone(it["next_at"])
        self.assertIn("needing a look 1", v["kpis"]["said"])
        self.assertEqual(v["kpis"]["health"].get("waiting", 0), 0)

    def test_FR_AUM1_AC_3_tests_on_each_commit_never_says_no_test_ran_where_ci_starts_on_a_push(self):
        prio, said = score.rank(self.loans, {"id": "tests_on_commit", "reason": ""}, {"commits_30d": 25,
                                                                                      "title": "Loans"})
        self.assertEqual(prio, "P3")
        self.assertIn("1 CI workflow start on a push", said)
        self.assertNotIn("ran no test", said)
        prio, said = score.rank(self.rooms, {"id": "tests_on_commit", "reason": ""}, {"commits_30d": 1,
                                                                                      "title": "Rooms"})
        self.assertEqual(said, "Rooms: 1 commit in 30 days ran no test on landing")
        self.assertEqual(score.plain("1 commit(s) landed"), "1 change landed")
        self.assertEqual(score.plain("When the gate fails twice in a day"), "When its check fails twice in a day")
        self.assertEqual(score.plain("its 2 CI workflows"), "its 2 workflows of automatic checks")
        self.assertNotIn("check or check", score.plain(score.NOT_APPLICABLE["failure_to_person"]))

    def test_FR_AUM1_AC_4_the_mode_is_chosen_only_by_the_personas_it_names_and_an_audit_run_says_why(self):
        from kernel.automations import AutomationRefused

        with self.assertRaises(AutomationRefused):
            mode.set_mode(self.loans, "audit", person=PERSON, persona="compliance")
        mode.set_mode(self.loans, "audit", person=PERSON, persona="developer")
        self.loans.log("material_added", {"name": "more.md"})
        arun.tick(self.factory, arun.Tools())
        t = trace.trace(self.factory, trace.latest(self.factory))
        self.assertEqual(t["outcome"], "would")
        self.assertIn("audit and trace only", t["steps"][-1]["text"])          # not "nothing to do: it ran as it should"
        self.assertEqual(t["project_title"], "Loans")
        acted = next(s["text"] for s in t["steps"] if s["text"].startswith("Acted as"))
        self.assertEqual(acted, f"Acted as {PERSON} (Developer), with their rights")

    def test_FR_AUM1_AC_2_each_record_a_run_wrote_opens_as_itself(self):
        t = trace.trace(self.factory, self.w["run"])
        rec = t["changed"][0]
        got = trace.trace(self.factory, rec["id"])
        self.assertEqual((got["kind"], got["seq"]), ("record", rec["seq"]))
        self.assertEqual(got["record"]["seq"], rec["seq"])
        self.assertNotIn("{", got["steps"][1]["text"])                           # who acted, in words

    def test_FR_AUM1_AC_5_ask_rihma_names_one_thing_says_a_machine_once_and_what_failed(self):
        a = chat.answer(self.factory, "where does the nightly gates workflow run?", None, "business_owner")
        self.assertIn("Nightly gates", a["answer"])
        self.assertIn("build-pc", a["answer"])
        a = chat.answer(self.factory, "what runs on build-server?", None, "developer")
        self.assertEqual(a["answer"].count("Nothing runs on build-server"), 1)
        self.assertNotIn("..", a["answer"])
        a = chat.answer(self.factory, "what does AU-001 do?", None, "business_owner")
        self.assertIn("Why it exists", a["answer"])
        a = chat.answer(self.factory, "which automations failed this week?", None, "operations")
        self.assertIn("Loans: Check tests (", a["answer"].split("Failed: ")[1])     # what failed, not "Check ran"


class PausedCheckTest(World):
    """M-160: a scheduled check paused keeps its settings and says paused on the map, never failed or not measured."""

    def test_FR_AUM1_AC_1_a_paused_check_is_said_paused_with_who_and_why_and_counted_paused(self):
        lp = self.loans.pid
        cstore.pause(self.loans, "secrets", person=PERSON, persona="developer", reason="moving the repository")
        v = amap.view(self.factory)                     # no clear_cache: checks.json moved, so it reads again
        it = {i["id"]: i for i in v["items"]}[f"{lp}:secrets"]
        self.assertEqual((it["health"], it["state"], it["next_at"]), ("paused", "paused", None))
        self.assertIn(PERSON, it["paused_why"])
        self.assertIn("moving the repository", it["paused_why"])
        self.assertEqual(v["kpis"]["health"].get("paused"), 1)
        self.assertIn("paused 1", v["kpis"]["said"])
        self.assertEqual(cstore.enabled(self.loans)["secrets"]["every"], "1d")
        cstore.resume(self.loans, "secrets", person=PERSON, persona="developer")
        it = {i["id"]: i for i in amap.view(self.factory)["items"]}[f"{lp}:secrets"]
        self.assertEqual((it["state"], it["paused"]), ("active", None))
        self.assertNotEqual(it["health"], "paused")


class RunnerBandTest(World):
    """M-162: the runner band lists where its label may run, and a label confirmed on a machine moves the band."""

    def test_FR_AUM1_AC_1_a_runner_band_lists_the_machines_and_resolves_once_a_machine_carries_its_label(self):
        from kernel import machines

        machines.remove(self.factory, "build-pc", person=PERSON, persona="developer")
        amap.clear_cache()
        bands = {b["key"]: b for b in amap.view(self.factory)["bands"]}
        band = bands["runner:build-box"]
        self.assertEqual([m["name"] for m in band["machines"]], ["build-server"])
        self.assertIn("host", band["this"])
        nightly = f"{self.loans.pid}:ci:.github/workflows/nightly.yml"
        self.assertIn(nightly, band["items"])
        machines.add(self.factory, {"name": "build-server", "labels": [*band["machines"][0]["labels"], "build-box"]},
                     person=PERSON, persona="developer")                      # what Runs here sends, signed
        bands = {b["key"]: b for b in amap.view(self.factory)["bands"]}       # read again at once: no stale cache
        self.assertNotIn("runner:build-box", bands)
        self.assertIn(nightly, bands["m:build-server"]["items"])
        self.assertEqual(machines.get(self.factory, "build-server")["address"], "build-server")   # the rest kept


if __name__ == "__main__":
    unittest.main()
