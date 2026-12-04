"""Health's checks run again as one job, followed on Jobs item by item (FR-HLT2-AC-7, FR-HLT2-AC-8).

A cause's checks, every failing check, a project's checks or every project's run inside the cockpit as one batch:
each check is a step that says its verdict in words, a project the signer may not run is that item failed with the
kernel's words while the others run, a check already running is skipped with why, Stop is honoured between two
checks, and one checks_batch_ran record ends it. Jobs lists the batch (kind checks) and its past. The route answers
202 with the batch and its progress, 409 while one runs. Ask Rihma proposes run_checks with how many checks on which
projects, for a named project with no project open too.

Generic fixtures: projects made in a temporary home; each check's measure is replaced, so nothing runs here.
"""

from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import batch_jobs, checks_batch  # noqa: E402
from kernel import progress as kprogress  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

WHO = {"person": "Dana Example", "persona": "developer"}
VERDICTS = {"secrets": {"verdict": "failed", "summary": "1 confirmed", "evidence": [], "cause": "secrets_real"},
            "ci": {"verdict": "not measured", "summary": "no repository", "evidence": [], "cause": "ci_repo_unknown"},
            "tests": {"verdict": "passed", "summary": "3 passed", "evidence": []}}


def measured(project, check, entry, person, persona, timeout):
    return dict(VERDICTS[check.kind])


class BatchCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(cstore, "_measure", side_effect=measured)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.forget)
        self.shop, self.blog = self.new(title="Shop"), self.new(title="Blog")
        for p in (self.shop, self.blog):
            cstore.enable(p, "secrets", **WHO)
            cstore.enable(p, "ci", **WHO)
        cstore.enable(self.blog, "tests", config={"source": "imported"}, **WHO)

    def forget(self):
        """This home's batches leave the process's registry with the test."""
        with kprogress._LIVE_LOCK:
            for key in [k for k in kprogress._LIVE if str(self.tmp) in k]:
                kprogress._LIVE.pop(key, None)

    def reporter(self, pairs):
        key = kprogress.key_for(factory_project(self.factory), checks_batch.KIND)
        rep = kprogress.register(key, kprogress.Reporter(checks_batch.KIND, checks_batch.summary(pairs),
                                                         stamp=self.factory.clock.stamp))
        checks_batch.plan(self.factory, rep, pairs)
        return rep

    def run_batch(self, pairs, persona="developer", **more):
        refused = checks_batch.authorise(self.factory, pairs, WHO["person"], persona)
        rep = self.reporter(pairs)
        out = checks_batch.run(self.factory, pairs, person=WHO["person"], persona=persona, progress=rep,
                               refused=refused, **more)
        return out, rep


class PairsTest(BatchCase):
    def test_FR_HLT2_AC_7_a_cause_gives_its_pairs_and_a_project_its_enabled_checks(self):
        for p in (self.shop, self.blog):
            cstore.run(p, "secrets", **WHO)
            cstore.run(p, "ci", **WHO)
        cstore.run(self.blog, "tests", **WHO)                  # passes: never among the failing
        self.assertEqual(sorted(checks_batch.pairs_for(self.factory, cause="secrets_real")),
                         sorted([(self.shop.pid, "secrets"), (self.blog.pid, "secrets")]))
        self.assertEqual(checks_batch.pairs_for(self.factory, projects=[self.blog.pid]),
                         [(self.blog.pid, "ci"), (self.blog.pid, "secrets"), (self.blog.pid, "tests")])
        self.assertEqual(sorted(checks_batch.pairs_for(self.factory, checks=["ci"])),
                         sorted([(self.shop.pid, "ci"), (self.blog.pid, "ci")]))
        failing = checks_batch.pairs_for(self.factory, failing=True)
        self.assertIn((self.shop.pid, "secrets"), failing)
        self.assertNotIn((self.blog.pid, "tests"), failing)
        self.blog.update_meta(archived=True)
        self.assertEqual([p for p, _ in checks_batch.pairs_for(self.factory, checks=["ci"])], [self.shop.pid])


class RunTest(BatchCase):
    def test_FR_HLT2_AC_7_each_run_is_recorded_and_one_batch_record_ends_it(self):
        pairs = checks_batch.pairs_for(self.factory, projects=[self.shop.pid, self.blog.pid])
        out, rep = self.run_batch(pairs)
        self.assertEqual(out["outcomes"], {"passed": 1, "failed": 2, "not_measured": 2, "refused": 0, "skipped": 0})
        self.assertEqual(len(self.shop.ledger().of_kind("check_ran")) + len(self.blog.ledger().of_kind("check_ran")), 5)
        rec = factory_project(self.factory).ledger().of_kind(checks_batch.RECORD)
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]["event"]["payload"]["n"], rec[0]["event"]["payload"]["person"]), (5, "Dana Example"))
        steps = rep.since(0)["steps"]
        said = steps[checks_batch.sid_of(self.shop.pid, "secrets")]["said"]
        self.assertEqual(said, "failed: A saved password or key, confirmed real")
        self.assertTrue(steps[checks_batch.sid_of(self.shop.pid, "ci")]["said"].startswith("not measured: "))
        self.assertEqual(rep.state, "done")
        self.assertEqual([r["via"] for r in cstore.results(self.shop, "ci")], ["batch"])

    def test_FR_HLT2_AC_8_jobs_lists_the_batch_item_by_item_and_its_past(self):
        pairs = checks_batch.pairs_for(self.factory, projects=[self.shop.pid, self.blog.pid])
        self.run_batch(pairs)
        live = [b for b in batch_jobs.live(self.factory) if b["kind"] == "checks"]
        self.assertEqual(len(live), 1)
        b = live[0]
        self.assertEqual((b["kind_said"], b["steps_total"], b["steps_done"]), ("Health checks run again", 5, 5))
        self.assertEqual(sorted(b["projects"]), ["Blog", "Shop"])
        item = next(i for i in b["items"] if i["id"] == checks_batch.sid_of(self.shop.pid, "secrets"))
        self.assertEqual(item["href"], f"#/p/{self.shop.pid}/checks?explain=secrets")
        past = [x for x in batch_jobs.past(self.factory) if x["kind"] == "checks"]
        self.assertEqual((len(past), past[0]["did"], len(past[0]["applied"])), (1, "ran", 5))

    def test_FR_HLT2_AC_8_a_refused_projects_item_fails_with_why_and_the_others_still_run(self):
        pairs = checks_batch.pairs_for(self.factory, projects=[self.blog.pid])
        refused = checks_batch.authorise(self.factory, pairs, WHO["person"], "product_owner")
        self.assertEqual(list(refused), [(self.blog.pid, "tests")])          # the test suite runs the project's code
        out, rep = self.run_batch(pairs, persona="product_owner")
        self.assertEqual((out["outcomes"]["refused"], out["ran"]), (1, 2))
        step = rep.since(0)["steps"][checks_batch.sid_of(self.blog.pid, "tests")]
        self.assertEqual(step["state"], "failed")
        self.assertIn("product_owner", step["why"])

    def test_FR_HLT2_AC_8_nothing_the_signer_may_run_is_refused_before_anything_runs(self):
        pairs = [(self.blog.pid, "tests")]
        with self.assertRaises(cstore.ChecksRefused):
            checks_batch.authorise(self.factory, pairs, WHO["person"], "end_user")
        with self.assertRaises(cstore.ChecksRefused):
            checks_batch.authorise(self.factory, pairs, "factory", "developer")
        with self.assertRaises(checks_batch.BatchRefused):
            checks_batch.authorise(self.factory, [], WHO["person"], "developer")
        self.assertEqual(self.blog.ledger().of_kind("check_ran"), [])

    def test_FR_HLT2_AC_7_a_check_already_running_is_skipped_with_why(self):
        with cstore._LOCK:
            cstore._RUNNING.add((self.shop.pid, "ci"))
        try:
            out, rep = self.run_batch([(self.shop.pid, "ci"), (self.shop.pid, "secrets")])
        finally:
            with cstore._LOCK:
                cstore._RUNNING.discard((self.shop.pid, "ci"))
        self.assertEqual((out["outcomes"]["skipped"], out["ran"]), (1, 1))
        self.assertIn("is running on", rep.since(0)["steps"][checks_batch.sid_of(self.shop.pid, "ci")]["why"])

    def test_FR_HLT2_AC_7_stop_is_honoured_between_two_checks(self):
        pairs = checks_batch.pairs_for(self.factory, projects=[self.shop.pid, self.blog.pid])
        rep = self.reporter(pairs)
        real = cstore.run

        def one_then_stop(*args, **kwargs):
            got = real(*args, **kwargs)
            rep.cancel({"person": "Pat Example"})
            return got

        with mock.patch.object(cstore, "run", side_effect=one_then_stop):
            out = checks_batch.run(self.factory, pairs, progress=rep, **WHO)
        self.assertEqual((out["ended"], out["ran"]), ("cancelled", 1))
        self.assertEqual(rep.state, "cancelled")
        rec = factory_project(self.factory).ledger().of_kind(checks_batch.RECORD)[-1]["event"]["payload"]
        self.assertEqual(rec["ended"], "cancelled")


class RouteTest(BatchCase):
    def api(self):
        from cockpit.health_more_routes import HealthMoreRoutes

        class Api(HealthMoreRoutes):
            def _who(self, body, pid):
                return body["person"], body["persona"]

        api = Api()
        api.factory = self.factory
        return api

    def test_FR_HLT2_AC_8_the_route_answers_with_the_batch_and_its_progress(self):
        from cockpit import server

        code, out = self.api().post_checks_run({"projects": [self.shop.pid], "wait": True, **WHO})
        self.assertEqual((code, out["total"], out["progress_url"]), (200, 2, "/api/checks/run/progress"))
        self.assertTrue(out["batch"].startswith("B-"))
        self.assertEqual(out["result"]["ran"], 2)
        code, prog = self.api().get_checks_run_progress({"since": "0"})
        self.assertEqual((code, prog["progress"]["state"]), (200, "done"))
        with self.assertRaises(server.ApiError):
            self.api().post_checks_run({"pairs": "secrets", **WHO})

    def test_FR_HLT2_AC_8_a_second_batch_while_one_runs_is_409_and_the_first_runs_behind(self):
        from cockpit import server

        gate = threading.Event()
        real = cstore.run

        def slow(*args, **kwargs):
            gate.wait(10)
            return real(*args, **kwargs)

        with mock.patch.object(cstore, "run", side_effect=slow):
            code, out = self.api().post_checks_run({"projects": [self.shop.pid], **WHO})
            self.assertEqual(code, 202)
            with self.assertRaises(server.ApiError) as err:
                self.api().post_checks_run({"projects": [self.shop.pid], **WHO})
            self.assertEqual(err.exception.status, 409)
            gate.set()
            key = kprogress.key_for(factory_project(self.factory), checks_batch.KIND)
            for _ in range(200):
                if kprogress.live(key).state != "running":
                    break
                threading.Event().wait(0.05)
        self.assertEqual(kprogress.live(key).state, "done")

    def test_FR_HLT2_AC_8_enable_recommended_turns_on_the_ready_kinds_first(self):
        import os

        from console_fakes import attached, git_repo

        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            fresh = attached(self.factory, git_repo(self.tmp / "docs", {"README.md": "# Docs\n"}), "Docs")
        fresh.update_meta(profile="knowledge_tooling")
        code, out = self.api().post_checks_run({"projects": [fresh.pid], "enable_recommended": True, "wait": True,
                                                **WHO})
        self.assertEqual(out["enabled"]["enabled"], [f"{fresh.pid}/secrets"])
        self.assertEqual(out["result"]["ran"], 1)

    def test_FR_HLT2_AC_8_enable_recommended_does_no_writes_when_409_conflict(self):
        import os

        from cockpit import server
        from console_fakes import attached, git_repo

        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            fresh = attached(self.factory, git_repo(self.tmp / "docs2", {"README.md": "# Docs\n"}), "Docs2")
        fresh.update_meta(profile="knowledge_tooling")
        gate = threading.Event()
        real = cstore.run

        def slow(*args, **kwargs):
            gate.wait(10)
            return real(*args, **kwargs)

        with mock.patch.object(cstore, "run", side_effect=slow):
            code, _ = self.api().post_checks_run({"projects": [self.shop.pid], **WHO})
            self.assertEqual(code, 202)
            with self.assertRaises(server.ApiError) as err:
                self.api().post_checks_run({"projects": [fresh.pid], "enable_recommended": True, **WHO})
            self.assertEqual(err.exception.status, 409)
            self.assertEqual(cstore.enabled(fresh), {})
            self.assertEqual(fresh.ledger().of_kind("check_enabled"), [])
            gate.set()
            key = kprogress.key_for(factory_project(self.factory), checks_batch.KIND)
            for _ in range(200):
                if kprogress.live(key).state != "running":
                    break
                threading.Event().wait(0.05)


class BatchChatTest(BatchCase):
    def test_FR_HLT2_AC_8_ask_runs_the_named_projects_checks_as_one_batch_with_no_project_open(self):
        from kernel.assistant import ask

        got = ask(self.factory, "run all checks on Blog", persona="developer")
        self.assertTrue(got["propose"], got["answer"])
        prop = got["propose"][0]["args"]
        self.assertEqual((prop["op"], prop["projects"]), ("run_checks", [self.blog.pid]))
        self.assertIn("3 check(s) on 1 project(s)", got["answer"])
        self.assertIn("follow it on Jobs", got["answer"])

    def test_FR_HLT2_AC_7_ask_run_the_failing_checks_again_proposes_run_checks(self):
        from kernel import checks_batch_chat

        cstore.run(self.shop, "secrets", **WHO)
        got = checks_batch_chat.answer(self.factory, "run the failing checks again", None, "developer")
        self.assertEqual(got["propose"][0]["args"]["op"], "run_checks")
        self.assertTrue(got["propose"][0]["args"]["failing"])
        self.assertIn("secrets on Shop", got["answer"])
        self.assertEqual(got["navigate"]["control"], "health_run_cause")
        from kernel.assistant import ask

        every = ask(self.factory, "re-run CI on every project", persona="developer")
        self.assertEqual(every["propose"][0]["args"]["op"], "run_checks", every["answer"])
        self.assertEqual(every["propose"][0]["args"]["checks"], ["ci"])

    def test_FR_HLT2_AC_7_ask_run_a_causes_checks_again(self):
        from kernel import checks_batch_chat

        for p in (self.shop, self.blog):
            cstore.run(p, "secrets", **WHO)
        got = checks_batch_chat.answer(self.factory, "run the checks of secrets_real again", None, "developer")
        self.assertEqual(got["propose"][0]["args"]["cause"], "secrets_real")
        self.assertIn("2 check(s) on 2 project(s)", got["answer"])
        named = checks_batch_chat.answer(self.factory, "run the checks of a saved password or key, confirmed real "
                                                       "again", None, "developer")
        self.assertEqual(named["propose"][0]["args"]["cause"], "secrets_real")

    def test_FR_HLT2_AC_8_ask_how_the_check_run_is_going(self):
        from kernel import checks_batch_chat

        none = checks_batch_chat.answer(self.factory, "how is the check run going?", None, "developer")
        self.assertIn("No batch of checks has run yet", none["answer"])
        self.run_batch([(self.shop.pid, "ci")])
        after = checks_batch_chat.answer(self.factory, "how is the check run going?", None, "developer")
        self.assertIn("ran 1 check(s), done", after["answer"])


if __name__ == "__main__":
    unittest.main()
