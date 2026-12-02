"""One verdict for a check run across Health, Incidents, run lanes, Review and Ask; archived projects' setup gaps
closed; a secret scan that judges tool output and demonstration folders as such; recommended checks that can measure
the project; every check named in a suggestion (FR-HLT1-AC-12..14, FR-CHK1-AC-11, FR-AUM1-AC-8..9).

What a second sweep of a real home found (2026-12-02): a secret scan whose hits needed a person's look was recorded
as failed, so it opened an incident titled "failed", Ask said "not healthy. Failing" and the run lanes counted it
failed while Health said Failed 0; archived projects kept their setup-gap incidents and were called at risk; a
re-judged scan listed hundreds of a fuzzer's captured session tokens as possibly real; "Enable & run recommended"
turned on checks that could never measure a static site; a suggestion said "4 check(s)" and named three. Each is
kept fixed here, on generic fixtures.
"""

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_fakes import PERSON  # noqa: E402
from test_health_incidents import Case  # noqa: E402

from kernel import (  # noqa: E402
    archived_state,
    automation_chat,
    automation_runs,
    automation_suggest,
    automation_trace,
    heal_wiring,
    health_chat,
    immune,
    project_archive,
    review_streams,
    run_events,
    track,
)
from kernel import assess_precise as ap  # noqa: E402
from kernel import incidents as inc  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.checks import recommend  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import read_json, write_json  # noqa: E402

LOOK = "3 need a look, 14 judged not secret (14 by rule)"
NOT_READ = "not measured: gh could not say the repository's default branch"


class NeedsALookIsNeverFailedTest(Case):
    def test_FR_HLT1_AC_12_a_look_is_said_as_one_in_incidents_run_lanes_review_and_ask(self):
        # one verdict per run, by its cause
        def outcome(cause, verdict="failed"):
            return run_events.outcome_of("check_ran", {"kind": "secrets", "verdict": verdict, "cause": cause})
        self.assertEqual([outcome("secrets_look"), outcome("secrets_unjudged"), outcome("secrets_noise"),
                          outcome("ci_failing")], ["look", "not_measured", "ok", "failed"])
        self.assertEqual(outcome("ci_repo_unknown", "not measured"), "not_measured")
        # an older record carries no cause: read by Health's rule, a run whose tests could not start never failed
        older = {"kind": "tests", "verdict": "failed", "summary": "error during collection: No module named app"}
        self.assertEqual(run_events.outcome_of("check_ran", older), "not_measured")
        # an incident opened under the older rule as "failed" for values to look at
        old = inc.open_incident(self.factory, kind="check_failed", where="check:secrets", message="failed: " + LOOK,
                                project=self.p.pid, by="the ledger sweep", cause="secrets_look")
        path = inc._path(self.factory, old["id"])
        write_json(path, read_json(path, None) | {"class": "check_failed",
                                                  "summary": "A check on Health failed (check:secrets): failed"})
        self.ran("secrets", "failed", LOOK, cause="secrets_look", judged={"real": 0, "look": 3, "noise": 14})
        heal_wiring.sweep(self.factory)
        [doc] = self.open_check_incidents("secrets")
        self.assertEqual(doc["id"], old["id"])
        self.assertEqual(doc["class"], "check_look")
        self.assertTrue(doc["message"].startswith("needs a look: "), doc["message"])
        self.assertTrue(doc["summary"].startswith("A check on Health needs a person's look"), doc["summary"])
        self.assertNotIn("failed", doc["summary"])
        self.assertNotEqual(immune.classify(doc)["classification"], "project bug")
        # a new look opens an incident that says so from the start
        where, said = heal_wiring._message("check_ran", {"check": "secrets", "kind": "secrets", "verdict": "failed",
                                                         "cause": "secrets_look", "summary": LOOK})
        self.assertEqual(said, "needs a look: " + LOOK)
        # the run lanes and Review
        runs = automation_runs.runs(self.factory, self.p)
        lane = next(lane for lane in runs["lanes"] if lane["item"] == "secrets")
        self.assertEqual([m["outcome"] for m in lane["marks"]], ["look"])
        self.assertNotIn("failed", lane["tail"])
        self.assertIn("1 need a look", lane["tail"])
        wrong = review_streams.WRONG_MORE["check_ran"][2]
        self.assertFalse(wrong({"kind": "secrets", "verdict": "failed", "cause": "secrets_look"}))
        self.assertTrue(wrong({"kind": "ci", "verdict": "failed", "cause": "ci_failing"}))
        # Ask: needs a person's look, never "not healthy" or "Failing" while nothing really fails
        said = health_chat.answer(self.factory, "is it healthy?", self.p, "developer")["answer"]
        self.assertIn("needs a person's look", said)
        self.assertIn("To look at (not a failure): Secret scan", said)   # the one state's words (FR-PST1)
        self.assertNotIn("not healthy", said)
        self.assertNotIn("Failing:", said)
        self.assertNotIn("failing check", said)                          # its incident closes once all are marked
        self.assertIn("the incident closes once none is left to look at", said)
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        said = health_chat.answer(self.factory, "is it healthy?", self.p, "developer")["answer"]
        self.assertIn("is not healthy", said)
        self.assertIn("Failing: CI/CD status", said)
        self.assertIn("To look at (not failures): Secret scan", said)
        self.assertNotIn("Secret scan", said.split("To look at (not failures):")[0])


class ArchivedProjectsSettleTest(Case):
    def test_FR_HLT1_AC_13_an_archived_projects_setup_gaps_close_its_track_is_not_at_risk_and_ask_says_restore(self):
        self.p.write("checks/results.json", {"ci": [{"verdict": "not measured", "summary": NOT_READ, "evidence": [],
                                                     "check": "ci", "kind": "ci", "at": self.factory.clock.stamp()}]})
        gap = inc.open_incident(self.factory, kind="check_failed", where="check:ci", message="not measured: " + NOT_READ,
                                project=self.p.pid, by="the ledger sweep")
        Canon(self.p).card("escalation", "T-002 did not pass its gate", refs={"task": "T-002"}, blocking=True)
        self.factory.clock.advance(days=4)
        project_archive.archive(self.factory, self.p.pid, person=PERSON, persona="business_owner", reason="a copy")
        p = self.factory.project(self.p.pid)
        heal_wiring.sweep(self.factory)                                 # never refused by the read-only ledger
        closed = inc.get(self.factory, gap["id"])
        self.assertEqual((closed["state"], closed["resolution"]["fixed"]), ("fixed", False))
        said = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("incident_closed")]
        self.assertEqual([(x["id"], x["project"]) for x in said], [(gap["id"], p.pid)])
        t = track.track(p)
        self.assertEqual((t["state"], t["reasons"]), ("not_measured", []))
        self.assertIn("archived", t["basis"])
        for q in ("is it healthy?", "how is it going?", "any incidents?"):
            got = archived_state.answer(self.factory, q, p, "business_owner")
            self.assertIsNotNone(got, q)
            self.assertIn("is archived", got["answer"])
        broken = health_chat.answer(self.factory, "what's broken?", p, "developer")
        self.assertEqual(broken["navigate"]["route"], "#/projects")
        self.assertNotIn("Investigate", broken["answer"])
        self.assertNotIn("Run now", broken["answer"])

    def test_FR_HLT1_AC_13_an_archived_mark_that_is_not_a_record_is_still_said_archived_never_a_crash(self):
        meta = self.p.meta
        meta["archived"] = True                         # an older or hand-edited project.json: a flag, not a record
        self.p.write("project.json", meta)
        p = self.factory.project(self.p.pid)
        broken = health_chat.answer(self.factory, "what's broken?", p, "developer")
        self.assertIn("is archived and read-only", broken["answer"])
        self.assertEqual(broken["navigate"]["route"], "#/projects")


class SecretScanJudgesFoldersTest(unittest.TestCase):
    TOKEN = "Xq7Rv2Lm9Tz4Wp8Kc3Nb6Hd1Yf5Gs0Ju"

    def judge(self, rel: str, line: str) -> tuple[str, str]:
        return ap.judge_line(rel, line)

    def test_FR_HLT1_AC_14_tool_caches_fuzz_runs_demo_folders_and_generated_tests_are_judged_by_rule(self):
        line = f'"X-CSRF-Token": "{self.TOKEN}",'
        quiet = {
            "pipeline/fuzz/.schemathesis/default/cache/crashes/ab12/GET_api_items.json": "cache",
            "pipeline/fuzz.pass2/run_admin.log": "recorded test or fuzz run",
            "app/frontend/.next/cache/.previewinfo": "cache",
            "demo/run0/output/app/backend/tests/test_audit.py": "demonstration",
            "examples/client/settings.py": "demonstration",
            "output/app/backend/tests/api/test_auth.py": "generated output",
        }
        for rel, word in quiet.items():
            verdict, why = self.judge(rel, f'PASSWORD = "{self.TOKEN}"' if rel.endswith(".py") else line)
            self.assertEqual(verdict, ap.LIKELY_NOT, rel)
            self.assertIn(word, why, rel)
        # a known credential format is never demoted by its folder, and a value in source code still needs a look
        github = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        self.assertNotEqual(self.judge("pipeline/fuzz/run_admin.log", f'token = "{github}"')[0], ap.LIKELY_NOT)
        self.assertNotEqual(self.judge("src/app/settings.py", f'PASSWORD = "{self.TOKEN}"')[0], ap.LIKELY_NOT)
        self.assertNotEqual(self.judge("src/app/tests/test_login.py", f'PASSWORD = "{self.TOKEN}"')[0],
                            ap.LIKELY_NOT)


class RecommendedChecksMeasureTest(Case):
    def site(self, files: dict[str, str]) -> Path:
        root = self.tmp / "site"
        root.mkdir(exist_ok=True)
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        return root

    def test_FR_CHK1_AC_11_checks_that_cannot_measure_the_code_wait_with_what_they_need(self):
        q = self.factory.new_project("Static site", mode="mixed", maturity="demo")
        q.update_meta(attached={"repo": str(self.site({"index.html": "<h1>Hi</h1>", "style.css": "h1{}"}))})
        rec = recommend.for_project(q, cstore.enabled(q))
        self.assertNotIn("tests", rec["ready"])
        self.assertNotIn("dependencies", rec["ready"])
        why = {w["kind"]: w["why"] for w in rec["waiting"]}
        self.assertIn("lockfile", why["dependencies"])
        self.assertIn("test", why["tests"])
        self.assertIn("ci", rec["ready"])                               # a check that can measure it stays ready
        # code with a manifest and tests keeps both ready
        r = self.factory.new_project("Service", mode="mixed", maturity="demo")
        root = self.tmp / "svc"
        for name, text in {"requirements.txt": "requests==2.0\n", "tests/test_app.py": "def test_x():\n    pass\n",
                           "pytest.ini": "[pytest]\n", "app.py": "x = 1\n"}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        r.update_meta(attached={"repo": str(root)})
        rec = recommend.for_project(r, cstore.enabled(r))
        self.assertTrue({"tests", "dependencies"} <= set(rec["ready"]), rec)


class RunsByHealthsVerdictTest(Case):
    def test_FR_AUM1_AC_8_the_run_timeline_tally_and_ask_count_each_run_by_its_cause(self):
        cstore.enable(self.p, "secrets", person=PERSON, persona="developer", every="1d")
        self.ran("secrets", "failed", "9 secret finding(s) in the workspace")            # before hits were weighed
        self.factory.clock.advance(hours=1)
        self.ran("secrets", "failed", LOOK, cause="secrets_look", judged={"real": 0, "look": 3, "noise": 14})
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        r = automation_runs.runs(self.factory, self.p)
        lane = next(lane for lane in r["lanes"] if lane["item"] == "secrets")
        self.assertEqual(lane["tail"], "every 1d: 2 runs, 1 need a look, 1 not measured")
        # each mark in words, and the Failed filter lists only a run that failed
        self.assertEqual([(m["said"], m["failed"]) for m in lane["marks"]],
                         [("not measured", False), ("needs a look", False)])
        ci = next(lane for lane in r["lanes"] if lane["item"] == "ci")
        self.assertEqual([m["failed"] for m in ci["marks"]], [True])
        t = automation_trace.trace(self.factory, lane["marks"][-1]["run"])
        self.assertEqual((t["outcome"], t["said"]), ("look", "needs a look"))
        said = " ".join(s["text"] for s in t["steps"])
        self.assertIn("Outcome: needs a look, judged by its cause", said)
        self.assertNotIn("judged failed", said)
        self.assertEqual(r["tally"].get("failed"), 1)
        self.assertIn("1 failed, 1 need a look, 1 not measured", r["said"])
        said = automation_chat.runs_answer(self.factory, self.p, "which automations failed this week")["answer"]
        self.assertIn("Failed: Check: ci (1).", said)
        self.assertNotIn("Check: secrets", said)
        band = automation_chat._band_line({"label": "Checks", "items": ["a", "b", "c"], "note": ""},
                                          {"a": {"kind": "check", "health": "failing"},
                                           "b": {"kind": "check", "health": "look"},
                                           "c": {"kind": "check", "health": "not_measured"}})
        self.assertIn("1 failing, 1 needing a look, 1 not measured", band)

    def test_FR_AUM1_AC_9_the_suggestion_names_every_check_it_counts(self):
        cstore.enable(self.p, "tests", person=PERSON, persona="developer")
        got = automation_suggest._check_failed({"checks": sorted(cstore.enabled(self.p)), "pid": self.p.pid}, None)
        self.assertIn("4 checks run on it (ci, dependencies, secrets, tests)", got["reason"])


if __name__ == "__main__":
    unittest.main()
