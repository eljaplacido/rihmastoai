"""Pages open fast on a real home: slow read models are kept per project while what they were read from stands,
measured again in the background past their fresh time, and warmed when the cockpit starts (FR-PRF1); the
scorecard's sentence counts each project once (FR-SCO1-AC-7).

The projects live in a temporary factory home with the test's own scorecard and fixes providers, which count how
often they are asked. No network is used; git runs only on repositories made for the test.
"""

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from fixes_fakes import tags_fix  # noqa: E402

from kernel import (agent_context, agent_drift, console_offers, context_audit, context_packs, fixes,  # noqa: E402
                    fixes_hub, insights_lens, origin_files, project_origin, scorecard)
from kernel.scorecard import Cell, Column, Provider  # noqa: E402


class Counted:
    """A scorecard provider that says ok on every project and counts the projects it measured."""

    def __init__(self, area: str = "perf") -> None:
        self.asked: list[str] = []
        self.provider = Provider(area, area.title(), columns=lambda p: [Column("x", "X")], cells=self.cells)

    def cells(self, project):
        self.asked.append(project.meta["title"])
        return {"x": Cell("ok")}


class Kept(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.new(title="Alpha"), self.new(title="Bravo")

    def use(self, provider: Provider) -> None:
        scorecard.register(provider)
        self.addCleanup(scorecard.unregister, provider.area)


class ScorecardTest(Kept):
    def test_FR_PRF1_AC_1_a_write_to_one_project_measures_that_projects_cells_again_and_no_other(self):
        from kernel.learn import factory_project

        platform = factory_project(self.factory)
        counted = Counted()
        self.use(counted.provider)
        first = scorecard.recent(self.factory, area="perf")
        self.assertEqual(sorted(counted.asked), ["Alpha", "Bravo", platform.meta["title"]])
        self.assertIn("measured_at", first)
        scorecard.recent(self.factory, area="perf")
        scorecard.recent(self.factory, area="perf", persona="it")
        self.assertEqual(len(counted.asked), 3)                       # kept: nothing measured again
        self.a.log("check_ran", {"kind": "tests"})                    # a signed write to Alpha only
        scorecard.recent(self.factory, area="perf")
        self.assertEqual(counted.asked.count("Alpha"), 2)
        self.assertEqual(len(counted.asked), 4)
        scorecard.recent(self.factory)                                # every area: the same kept cells
        self.assertEqual(len(counted.asked), 4)
        platform.log("automation_ran", {"action": "watch"})                         # the platform's own log, and
        (self.factory.home / "cockpit").mkdir(exist_ok=True)                        # the ledgers' heads: no setting
        (self.factory.home / "cockpit" / "heads.json").write_text("{}", encoding="utf-8")
        scorecard.recent(self.factory, area="perf")
        self.assertEqual(counted.asked[4:], [platform.meta["title"]])    # Rihmasto's own row only, never every row
        scorecard.recent(self.factory, area="perf", fresh=True)
        self.assertEqual(len(counted.asked), 8)

    def test_FR_PRF1_AC_1_setting_or_pausing_an_automation_measures_the_cells_again(self):
        from automation_fixture import AUTOMATION
        from console_fakes import PERSON

        from kernel import automations as au
        from kernel.learn import factory_project

        factory_project(self.factory)
        counted = Counted()
        self.use(counted.provider)
        scorecard.recent(self.factory, area="perf")
        fixed = fixes_hub.kept(self.factory)
        packs = context_packs.kept(self.factory, self.b)
        n = len(counted.asked)
        # Set and paused on the Automations page: the home's automations file and Rihmasto's own log change, no
        # project's records (the Automations area and the fixes read the automations file)
        a = au.add(self.factory, dict(AUTOMATION, scope={"kind": "project", "projects": [self.a.pid]}),
                   person=PERSON, persona="developer")
        scorecard.recent(self.factory, area="perf")
        self.assertIn("Alpha", counted.asked[n:])
        m = len(counted.asked)
        au.pause(self.factory, a["id"], person=PERSON, persona="developer")
        scorecard.recent(self.factory, area="perf")
        self.assertIn("Alpha", counted.asked[m:])
        self.assertNotEqual(fixes_hub.kept(self.factory).mark, fixed.mark)            # the fixes read them too
        self.assertIs(context_packs.kept(self.factory, self.b).value, packs.value)    # the packs do not

    def test_FR_PRF1_AC_1_a_cell_past_its_fresh_time_is_served_with_when_it_was_measured_and_measured_again_behind(
            self):
        from kernel import kept_answers, scorecard_kept

        counted = Counted()
        self.use(counted.provider)
        old = scorecard.recent(self.factory, area="perf")
        with mock.patch.object(scorecard_kept.CELLS, "fresh_s", 0.0):
            time.sleep(1.1)
            served = scorecard.recent(self.factory, area="perf")
            self.assertTrue(served["refreshing"])
            self.assertEqual(served["measured_at"], old["measured_at"])     # never shown as measured now
            self.assertTrue(kept_answers.idle(30))
            self.assertEqual(len(counted.asked), 4)                          # measured again in the background
        again = scorecard.recent(self.factory, area="perf")
        self.assertFalse(again["refreshing"])
        self.assertGreater(again["measured_at"], old["measured_at"])

    def test_FR_PRF1_AC_1_the_matrix_says_when_its_grid_was_measured_and_that_it_is_measured_again(self):
        js = (Path(__file__).resolve().parents[1] / "cockpit" / "static" / "scorecard.js").read_text(encoding="utf-8")
        said = js[js.index("function asOf("):]
        self.assertIn("data.measured_at", said)
        self.assertIn("ago(data.measured_at)", said)
        self.assertIn("data.refreshing", said)
        self.assertIn("asOf(data)", js[js.index("export function matrix("):js.index("function asOf(")])

    def test_FR_SCO1_AC_7_homes_now_vs_should_counts_each_project_once_as_the_kernel_does(self):
        js = (Path(__file__).resolve().parents[1] / "cockpit" / "static" / "nowshould.js").read_text(encoding="utf-8")
        said = js[js.index("export function lineOf("):js.index("export function gaps(")]
        self.assertIn("worst(r) === s", said)                         # once per project, by its worst problem
        self.assertIn("with no problem found", js)
        self.assertNotIn("rows.filter((r) => (r.tally || {})[s])", said)   # never once per kind of problem

    def test_FR_SCO1_AC_7_the_sentence_counts_each_project_once_by_its_worst_problem(self):
        rows = [{"tally": {"failing": 1, "look": 3, "not_measured": 2}}, {"tally": {"look": 2, "gap": 1}},
                {"tally": {"look": 1}}, {"tally": {"not_measured": 1, "ok": 4}}, {"tally": {"ok": 5}}]
        said = scorecard.line(rows)
        self.assertEqual(said, "5 projects: 1 failing, 2 need a look, 1 not measured, 1 with no problem found")
        numbers = [int(part.split()[0]) for part in said.split(": ", 1)[1].split(", ")]
        self.assertEqual(sum(numbers), len(rows))                     # the parts add up to the whole
        self.assertEqual(scorecard.line(rows[2:3]), "1 project: 1 needs a look")
        self.assertEqual(scorecard.line(rows[4:]), "1 project: everything measured is as it should be")


class OriginTest(Kept):
    def test_FR_PRF1_AC_2_where_a_project_lives_is_kept_until_its_records_or_commits_change(self):
        src = git_repo(self.tmp / "loans", {"app.py": "print(1)\n", "Dockerfile": "FROM python\n"})
        self.a.write("adopted.json", {"source": str(src), "source_kind": "path"})
        with mock.patch.object(origin_files.Tree, "_walked", autospec=True,
                               side_effect=origin_files.Tree._walked) as walked:
            first = project_origin.resolve(self.a, sessions=False)
            self.assertEqual(walked.call_count, 1)
            self.assertEqual(project_origin.resolve(self.a, sessions=False), first)
            project_origin.origin(self.a)
            self.assertEqual(walked.call_count, 1)                    # kept: the folder is not walked again
            (src / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "add", "-A"], cwd=src,
                           check=True, capture_output=True)
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "c"],
                           cwd=src, check=True, capture_output=True)
            again = project_origin.resolve(self.a, sessions=False)  # a commit in its folder: read again
            self.assertEqual(walked.call_count, 2)
        self.assertIn("compose", {d["kind"] for d in again["deploy"]})

    def test_FR_PRF1_AC_2_deploy_targets_are_matched_by_name_only_on_the_files_that_can_be_one(self):
        tree = origin_files.Tree.__new__(origin_files.Tree)
        tree.root, tree.rev, tree.truncated = self.tmp, None, False
        tree.files = [f"src/pkg{i}/mod{i}.py" for i in range(3000)] + [
            "Dockerfile", "deploy/fly.toml", "examples/Dockerfile", "docs/deploying-to-azure.md", "infra/main.bicep"]
        calls = []
        rules = tuple((k, label, (lambda m: lambda name, rel: calls.append(rel) or m(name, rel))(m))
                      for k, label, m in origin_files.DEPLOY_FILES)
        with mock.patch.object(origin_files, "DEPLOY_FILES", rules):
            found = {t["kind"]: t["paths"] for t in origin_files.deploy_targets(tree)}
        self.assertEqual(found, {"dockerfile": ["Dockerfile"], "fly": ["deploy/fly.toml"],
                                 "deploy_doc": ["docs/deploying-to-azure.md"], "bicep": ["infra/main.bicep"]})
        self.assertLess(len(calls), 100)                              # not 18 rules x 3005 files


class FixesTest(Kept):
    def provide(self, made):
        asked = []

        def provider(factory, project):
            asked.append(project.pid if project is not None else None)
            return made(factory, project)

        fixes.register("test-area", provider)
        self.addCleanup(fixes.unregister, "test-area")
        return asked

    def test_FR_PRF1_AC_3_the_fixes_are_kept_until_a_project_changes_and_say_when_they_were_measured(self):
        from kernel import kept_answers

        def untagged(f, p):
            return [tags_fix([x.pid for x in ([p] if p else f.projects()) if not x.meta.get("tags")])]

        c, d = self.new(title="Charlie"), self.new(title="Delta")
        asked = self.provide(untagged)
        first = fixes_hub.view(self.factory)
        self.assertIn("measured_at", first)
        self.assertEqual(sorted(first["fixes"][0]["projects"]), sorted([self.a.pid, self.b.pid, c.pid, d.pid]))
        fixes_hub.view(self.factory)
        fixes_hub.suggest(self.factory)
        self.assertEqual(asked, [None])                               # kept
        self.b.update_meta(tags=["fixed"])                            # the fix applied on Bravo
        after = fixes_hub.view(self.factory)
        self.assertEqual(asked[:2], [None, self.b.pid])               # Bravo's fixes read now, no other project's
        self.assertNotIn(self.b.pid, after["fixes"][0]["projects"])   # the applied fix is gone at once
        self.assertEqual((after["refreshing"], after["measured_at"]), (True, first["measured_at"]))
        self.assertTrue(kept_answers.idle(30))
        self.assertEqual(asked[2:], [None])                           # and the whole list in the background
        self.assertFalse(fixes_hub.view(self.factory)["refreshing"])

    def test_FR_PRF1_AC_3_applying_a_fix_on_named_projects_reads_the_fixes_of_those_projects_only(self):
        c = self.new(title="Charlie")
        asked = self.provide(lambda f, p: [tags_fix([x.pid for x in ([p] if p else f.projects())])])
        out = fixes.apply(self.factory, ["test-area.tags"], person="Ada", persona="developer",
                          projects=[self.a.pid, c.pid], run=lambda op, pid, args, person, persona: {"ok": True})
        self.assertEqual(sorted(asked), sorted([self.a.pid, c.pid]))   # never every project (None)
        self.assertEqual(sorted(r["project"] for r in out["applied"]), sorted([self.a.pid, c.pid]))


class PacksTest(Kept):
    def test_FR_PRF1_AC_4_a_projects_context_packs_are_built_once_for_every_view_until_it_changes(self):
        built = []
        real = context_packs.build

        def counting(factory, project, pack_id, **kw):
            built.append(pack_id)
            return real(factory, project, pack_id, **kw)

        with mock.patch.object(context_packs, "build", counting):
            first = context_packs.every(self.factory, self.a)
            self.assertEqual(len(built), len(context_packs.PACKS))
            self.assertEqual(context_packs.every(self.factory, self.a), first)
            self.assertTrue(context_packs.kept(self.factory, self.a).measured_at)
            self.assertEqual(len(built), len(context_packs.PACKS))     # kept
            self.a.update_meta(title="Alpha two")                      # its records changed: built again
            context_packs.every(self.factory, self.a)
            self.assertEqual(len(built), 2 * len(context_packs.PACKS))
            del built[:]
            developer = context_packs.every(self.factory, self.a, persona="developer")
            self.assertEqual(sorted(built), sorted(context_packs.PERSONA_PACKS))    # only what a persona changes
            self.assertEqual([p["id"] for p in developer], list(context_packs.PACKS))

    def test_FR_PRF1_AC_11_the_context_map_never_builds_packs_while_the_page_waits_once_any_are_kept(self):
        import threading

        from kernel import kept_answers

        built: list[tuple[str, str | None, bool]] = []
        real = context_packs.build
        here = threading.get_ident()

        def watched(factory, project, pack_id, **kw):
            built.append((pack_id, kw.get("persona"), threading.get_ident() == here))
            return real(factory, project, pack_id, **kw)

        with mock.patch.object(context_packs, "build", watched):
            base, _, refreshing = context_packs.rows(self.factory, self.a)     # nothing kept yet: built now
            self.assertFalse(refreshing)
            self.assertTrue(all(in_request for _, _, in_request in built))
            del built[:]
            # a persona's first look: the persona-less rows at once, its two packs built behind
            rows, measured_at, refreshing = context_packs.rows(self.factory, self.a, persona="business_owner")
            self.assertTrue(refreshing and measured_at)
            self.assertEqual([r["id"] for r in rows], [r["id"] for r in base])
            self.assertTrue(kept_answers.idle(30))
            self.assertEqual(sorted(b[0] for b in built), sorted(context_packs.PERSONA_PACKS))
            self.assertFalse(any(in_request for _, _, in_request in built), built)
            self.assertFalse(context_packs.rows(self.factory, self.a, persona="business_owner")[2])   # its own now
            del built[:]
            # a write to the project: the rows kept are served, marked refreshing, and built again behind
            self.a.log("project_changed", {"why": "a test write"})
            rows, measured_at, refreshing = context_packs.rows(self.factory, self.a)
            self.assertTrue(refreshing and measured_at)
            self.assertEqual([r["id"] for r in rows], [r["id"] for r in base])
            self.assertEqual([b for b in built if b[2]], [])
            self.assertTrue(kept_answers.idle(30))
            self.assertEqual(len(built), len(context_packs.PACKS))
            self.assertFalse(any(in_request for _, _, in_request in built), built)
            self.assertFalse(context_packs.rows(self.factory, self.a)[2])

    def test_FR_PRF1_AC_11_agent_operations_never_builds_packs_while_the_page_waits_after_a_write(self):
        import threading

        from kernel import agentops_cache, kept_answers

        agentops_cache.forget()
        self.addCleanup(agentops_cache.forget)
        built: list[bool] = []
        real = context_packs.build
        here = threading.get_ident()

        def watched(factory, project, pack_id, **kw):
            built.append(threading.get_ident() == here)
            return real(factory, project, pack_id, **kw)

        with mock.patch.object(context_packs, "build", watched):
            first = agentops_cache.project_audit(self.factory, self.a)      # nothing kept yet: built now
            self.assertTrue(built and all(built))
            self.assertFalse(first.get("refreshing"))
            del built[:]
            self.a.log("project_changed", {"why": "a test write"})       # the project's mark changes
            served = agentops_cache.project_audit(self.factory, self.a)
            self.assertEqual([b for b in built if b], [])                   # nothing built in the caller's thread
            self.assertTrue(served["refreshing"] and served["measured_at"])
            self.assertEqual([p["id"] for p in served["packs"]], [p["id"] for p in first["packs"]])
            self.assertTrue(kept_answers.idle(30))                          # built again in the background
            self.assertEqual(len(built), len(context_packs.PACKS))
            again = agentops_cache.project_audit(self.factory, self.a)
            self.assertFalse(again.get("refreshing"))
            with agentops_cache.whole():                                    # a signed write reads them built
                self.assertFalse(agentops_cache.project_audit(self.factory, self.a).get("refreshing"))

    def test_FR_PRF1_AC_4_the_agent_context_of_a_commit_is_read_with_one_git_process_for_its_files(self):
        repo = git_repo(self.tmp / "agents", {"CLAUDE.md": "Run `make test`.\n", "AGENTS.md": "Use ruff.\n",
                                              ".cursor/rules/style.mdc": "be brief\n", "app.py": "x = 1\n",
                                              ".claude/commands/ship.md": "ship it\n"})
        real = subprocess.run
        runs = []

        def counting(argv, *a, **kw):
            runs.append(argv)
            return real(argv, *a, **kw)

        with mock.patch.object(subprocess, "run", counting):
            ctx = agent_context.from_git(repo, "main")
        self.assertGreaterEqual(sum(ctx["counts"].values()), 3)
        self.assertLessEqual(len(runs), 2, runs)                     # the listing, then every file at once


class ConsoleTest(Kept):
    def test_FR_PRF1_AC_5_the_consoles_offers_from_a_commit_are_read_once_with_one_git_process_for_the_files(self):
        src = git_repo(self.tmp / "web", {"Makefile": "build:\n\techo b\n", "package.json": '{"scripts": {"t": "x"}}',
                                          "tests/test_a.py": "def test_a():\n    pass\n", "README.md": "web\n"})
        bare = self.tmp / "web.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(src), str(bare)], check=True, capture_output=True)
        real = subprocess.run
        runs = []

        def counting(argv, *a, **kw):
            runs.append(argv)
            return real(argv, *a, **kw)

        with mock.patch.object(subprocess, "run", counting):
            first = console_offers.from_repository(bare)
            self.assertLessEqual(len(runs), 2, runs)
            self.assertEqual(console_offers.from_repository(bare), first)
            self.assertLessEqual(len(runs), 2, runs)                 # the same commit: nothing read again
        self.assertIn("make build", [o["line"] for o in first])


class LensTest(Kept):
    def test_FR_PRF1_AC_6_insights_reads_the_kept_scorecard_and_fixes(self):
        counted = Counted()
        self.use(counted.provider)
        asked = []
        fixes.register("test-area", lambda f, p: asked.append(p) or [])
        self.addCleanup(fixes.unregister, "test-area")
        insights_lens.lens(self.factory, "it")
        n, m = len(counted.asked), len(asked)
        self.assertEqual(n, 2)
        insights_lens.lens(self.factory, "it")
        insights_lens.lens(self.factory, "business_owner")
        self.assertEqual((len(counted.asked), len(asked)), (n, m))    # a second lens measures nothing again

    def test_FR_PRF1_AC_6_a_personas_lens_is_kept_for_the_page_until_a_project_changes(self):
        real, read = insights_lens.lens, []

        def counting(factory, persona, project=None):
            read.append(persona)
            return real(factory, persona, project)

        with mock.patch.object(insights_lens, "lens", counting):
            first = insights_lens.kept(self.factory, "it")
            again = insights_lens.kept(self.factory, "it")
            self.assertEqual(read, ["it"])                            # kept: the questions are not answered again
            self.assertEqual((again["measured_at"], again["questions"]), (first["measured_at"], first["questions"]))
            insights_lens.kept(self.factory, "business_owner")
            self.a.log("check_ran", {"kind": "tests"})
            insights_lens.kept(self.factory, "it")
        self.assertEqual(read, ["it", "business_owner", "it"])

    def test_FR_PRF1_AC_6_where_the_work_went_is_kept_for_insights_until_a_project_changes(self):
        from kernel import work_balance

        real, read = work_balance.read, []

        def counting(factory, **kw):
            read.append(kw.get("window"))
            return real(factory, **kw)

        with mock.patch.object(work_balance, "read", counting):
            first = work_balance.kept_read(self.factory, window="30d")
            self.assertEqual(work_balance.kept_read(self.factory, window="30d")["measured_at"], first["measured_at"])
            self.assertEqual(read, ["30d"])
            self.b.log("check_ran", {"kind": "tests"})
            work_balance.kept_read(self.factory, window="30d")
        self.assertEqual(read, ["30d", "30d"])


class SyncTest(Kept):
    def test_FR_PRF1_AC_7_a_pages_sync_alerts_are_kept_per_project_and_the_signed_investigation_reads_now(self):
        read = []
        real = agent_drift._project_alerts

        def counting(project):
            read.append(project.pid)
            return real(project)

        with mock.patch.object(agent_drift, "_project_alerts", counting):
            page = agent_drift.investigate_sync(self.factory, None, fresh=False)
            agent_drift.investigate_sync(self.factory, None, fresh=False)
            self.assertEqual(sorted(read), sorted([self.a.pid, self.b.pid]))
            self.assertTrue(page["at"])
            agent_drift.investigate_sync(self.factory, self.a)               # the signed POST's read: now
            self.assertEqual(len(read), 3)


class WarmTest(Kept):
    def test_FR_PRF1_AC_8_the_cockpit_measures_the_slow_read_models_in_the_background_when_it_starts(self):
        from cockpit import warm

        counted = Counted()
        self.use(counted.provider)
        took = warm.run(self.factory)
        self.assertEqual(set(took), {"scorecard", "suggested fixes", "sync alerts", "context health", "data stores"})
        n = len(counted.asked)
        self.assertEqual(sorted(set(counted.asked)), ["Alpha", "Bravo"])
        scorecard.recent(self.factory)
        scorecard.recent(self.factory, area="perf")
        self.assertEqual(len(counted.asked), n)                       # the page reads what was warmed
        with mock.patch.dict(os.environ, {"RIHMA_NO_WARM": "1"}):
            self.assertIsNone(warm.start(self.factory))

    def test_FR_PRF1_AC_8_after_a_restart_the_first_page_is_served_what_was_kept_saying_when_it_was_measured(self):
        from cockpit import kept_snapshot, warm
        from kernel import kept_answers

        counted = Counted()
        self.use(counted.provider)
        fixes.register("test-area", lambda f, p: [tags_fix([self.a.pid])])
        self.addCleanup(fixes.unregister, "test-area")
        said = []
        warm.warm(self.factory, said.append, rounds=0)                # measure, then write the snapshot
        self.assertTrue(kept_snapshot.path(self.factory).is_file())
        from kernel import data_stores

        self.assertIn(kept_snapshot.path(self.factory).name, data_stores.STORE_INFO["_cockpit"][1])   # named
        before = scorecard.recent(self.factory, area="perf")
        health = context_audit.audit(self.factory, commands=False)
        n = len(counted.asked)
        kept_answers.forget_all()                                     # the cockpit stops and starts again
        self.assertGreater(kept_snapshot.load(self.factory), 0)
        with (mock.patch.object(kept_answers, "refresh"),
              mock.patch.object(context_packs, "build", side_effect=AssertionError("built again"))):
            served = scorecard.recent(self.factory, area="perf")
            again = context_audit.audit(self.factory, commands=False)  # Context health: no pack built
        self.assertEqual((served["measured_at"], served["refreshing"]), (before["measured_at"], True))
        self.assertEqual((again["health"], again["measured_at"], again["refreshing"]),
                         (health["health"], health["measured_at"], True))
        self.assertEqual(len(counted.asked), n)                       # served at once from the snapshot
        scorecard.recent(self.factory, area="perf")
        self.assertEqual(fixes_hub.view(self.factory)["fixes"][0]["projects"], [self.a.pid])
        self.assertTrue(kept_answers.idle(30))                        # and measured again in the background
        self.assertGreater(len(counted.asked), n)
        kept_snapshot.save(self.factory)
        self.b.update_meta(title="Bravo two")      # changed while the cockpit was stopped: served, measured again
        kept_answers.forget_all()
        kept_snapshot.load(self.factory)
        m = len(counted.asked)
        with mock.patch.object(kept_answers, "refresh") as again:
            stopped = scorecard.recent(self.factory, area="perf")
        self.assertEqual((counted.asked[m:], stopped["refreshing"]), ([], True))
        self.assertTrue(again.called)
        self.a.update_meta(title="Alpha two")      # a write after the start: that project is measured when asked
        with mock.patch.object(kept_answers, "refresh"):
            scorecard.recent(self.factory, area="perf")
        self.assertEqual(counted.asked[m:], ["Alpha two"])


if __name__ == "__main__":
    unittest.main()
