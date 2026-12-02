"""The window after a restart is fast too (FR-PRF1-AC-9, FR-PRF1-AC-10; sweep SW-perf-1 and SW-perf-2).

After a restart the pages were served the snapshot's answers, yet the first context map, Agent operations and
Connections waited 4 to 30 seconds: the packs are never written down and were built while the page waited, four
projects' packs were measured again beside every page, a project that changed while the cockpit was stopped was
measured while the page waited, Connections walked the home's every file one stat at a time, and Your feedback ran
three to five git processes per report. Here: a temporary home, the test's own scorecard provider, and git only on
repositories made for the test.
"""

import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import GIT_ID, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_perf_kept import Counted  # noqa: E402

from cockpit import kept_snapshot, warm  # noqa: E402
from kernel import agentops_cache, context_audit, context_packs, kept_answers, scorecard  # noqa: E402


class Restart(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.new(title="Alpha"), self.new(title="Bravo")
        counted = Counted()
        scorecard.register(counted.provider)
        self.addCleanup(scorecard.unregister, counted.provider.area)

    def restart(self) -> None:
        """Measure and write the snapshot, then stop and start: only the snapshot is kept."""
        warm.warm(self.factory, lambda _: None, rounds=0)
        kept_answers.idle(30)
        kept_answers.forget_all()
        agentops_cache.forget()
        self.assertGreater(kept_snapshot.load(self.factory), 0)


class RestartTest(Restart):
    def test_FR_PRF1_AC_9_after_a_restart_the_context_map_is_served_the_sizes_kept_while_its_packs_are_built(self):
        before, _, _ = context_packs.rows(self.factory, self.a)       # the sizes kept: no persona's
        self.restart()
        with (mock.patch.object(kept_answers, "refresh") as again,
              mock.patch.object(context_packs, "build", side_effect=AssertionError("built while the page waits"))):
            rows, measured_at, refreshing = context_packs.rows(self.factory, self.a, persona="operations")
            ops = agentops_cache.project_audit(self.factory, self.a)            # Agent operations: the same
        self.assertTrue(refreshing and measured_at)
        self.assertEqual([r["id"] for r in rows], [r["id"] for r in before])
        self.assertEqual([r.get("tokens") for r in rows if "unavailable" not in r],
                         [r.get("tokens") for r in before if "unavailable" not in r])
        self.assertTrue(again.called)                                          # and built in the background
        self.assertTrue(ops["refreshing"])
        self.assertEqual({p["id"] for p in ops["_packs"]}, {r["id"] for r in rows if "unavailable" not in r})
        context_packs.kept(self.factory, self.a, persona="operations")         # once built: the packs themselves
        self.assertFalse(context_packs.rows(self.factory, self.a, persona="operations")[2])

    def test_FR_PRF1_AC_9_agent_operations_says_its_sizes_are_kept_and_a_signed_audit_waits_for_the_packs(self):
        from kernel import agentops_actions

        self.restart()
        with (mock.patch.object(kept_answers, "refresh"),
              mock.patch.object(context_packs, "build", side_effect=AssertionError("built while the page waits"))):
            view = agentops_actions.read(self.factory, pid=self.a.pid)
        self.assertTrue(view["context"]["refreshing"] and view["context"]["measured_at"])    # said, never as now
        with mock.patch.object(context_packs, "restored", side_effect=AssertionError("a signed audit of sizes")):
            done = agentops_actions.record(self.factory, pid=self.a.pid, window="30d", person="Aino Virtanen",
                                           persona="developer")
        self.assertIs(done["context"]["refreshing"], False)                  # every pack built, every proposal made

    def test_FR_PRF1_AC_8_a_project_changed_while_the_cockpit_was_stopped_is_served_and_measured_again(self):
        warm.warm(self.factory, lambda _: None, rounds=0)
        kept_answers.idle(30)
        self.b.log("check_ran", {"kind": "tests"})                  # a check's run while the cockpit is stopped
        kept_answers.forget_all()
        kept_snapshot.load(self.factory)
        with (mock.patch.object(kept_answers, "refresh") as again,
              mock.patch.object(context_packs, "build", side_effect=AssertionError("built while the page waits"))):
            health = context_audit.audit(self.factory, commands=False)
            cards = scorecard.recent(self.factory, area="perf")
        self.assertTrue(health["refreshing"] and cards["refreshing"] and again.called)

    def test_FR_PRF1_AC_9_the_background_measure_gives_way_to_a_page_being_served(self):
        pages, started = warm.Pages(), []
        with pages.serving():
            t = threading.Thread(target=warm._each, args=(self.factory, lambda p: started.append(p.pid), pages,
                                                          warm.REFRESH_WORKERS))
            t.start()
            time.sleep(0.3)
            self.assertEqual(started, [])                              # waits while the page is served
        t.join(10)
        self.assertEqual(sorted(started), sorted([self.a.pid, self.b.pid]))
        self.assertEqual(warm.REFRESH_WORKERS, 1)
        fresh = [name for name, _ in warm.steps(self.factory, fresh=True, pages=pages)]
        self.assertEqual(fresh[0], "context health")

    def test_FR_PRF1_AC_9_the_snapshot_is_read_back_before_the_first_page_is_served(self):
        with (mock.patch.object(kept_snapshot, "load", return_value=3) as load,
              mock.patch.object(warm, "warm") as measure, mock.patch.dict(os.environ, {"RIHMA_NO_WARM": ""})):
            thread = warm.start(self.factory, quiet=True)
            self.assertTrue(load.called)                               # before start returns, not in its thread
        thread.join(5)
        self.assertEqual(measure.call_args.kwargs["loaded"], 3)

    def test_FR_PRF1_AC_10_a_large_stores_count_is_kept_across_a_restart(self):
        from kernel import data_stores

        big = self.factory.home / "exports"
        big.mkdir(parents=True, exist_ok=True)
        for i in range(8):
            (big / f"e{i}.zip").write_bytes(b"z" * 10)
        self.addCleanup(data_stores.forget_sizes)
        with mock.patch.object(data_stores, "BIG", 5):
            first = {r["store"]: r for r in data_stores.stores(self.factory, outside=False)}["exports"]
            kept_snapshot.save(self.factory)
            data_stores.forget_sizes()                                  # the cockpit stops and starts again
            kept_snapshot.load(self.factory)
            with mock.patch.object(data_stores, "size_of", side_effect=AssertionError("walked while the page waits")):
                again = {r["store"]: r for r in data_stores.stores(self.factory, outside=False, only="exports")}
        self.assertEqual((again["exports"]["files"], again["exports"]["counted_at"]),
                         (first["files"], first["counted_at"]))
        self.assertIn("data stores", [name for name, _ in warm.steps(self.factory)])


class ReadOnceTest(FactoryTestCase):
    def test_FR_PRF1_AC_10_a_stores_size_is_read_from_its_folders_listing(self):
        from kernel.context_map import size_of

        root = self.tmp / "store"
        for i in range(30):
            (root / f"d{i % 3}").mkdir(parents=True, exist_ok=True)
            (root / f"d{i % 3}" / f"f{i}.txt").write_bytes(b"x" * i)
        with (mock.patch.object(Path, "rglob", side_effect=AssertionError("walked one stat at a time")),
              mock.patch.object(Path, "stat", wraps=Path.stat, autospec=True) as stat):
            got = size_of(root)
        self.assertEqual(got, (sum(range(30)), 30))
        self.assertLessEqual(stat.call_count, 1)

    def test_FR_PRF1_AC_10_your_feedbacks_loop_reads_git_once_for_every_report(self):
        from kernel import signal_loop as sl

        repo = git_repo(self.tmp / "repo", {"a.txt": "a"})
        shas = []
        for i in range(6):
            (repo / "a.txt").write_text(f"a{i}", encoding="utf-8")
            subprocess.run(["git", *GIT_ID, "commit", "-qam", f"fix {i}"], cwd=repo, check=True, capture_output=True)
            shas.append(subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                                       check=True).stdout.strip())
        recs = [{"id": f"FB-{i}", "fixed_commit": s[:9], "status": "fixed"} for i, s in enumerate(shas)]
        recs.append({"id": "FB-9", "fixed_commit": "abcdef1", "status": "fixed"})      # a commit not held here
        calls = []
        real = sl._git

        def counted(*args):
            calls.append(args[1])
            return real(*args)

        with (mock.patch.object(sl, "_git", side_effect=counted),
              mock.patch("kernel.store.REPO_ROOT", repo)):
            git = sl.reader(None, True, recs)
            loops = [sl.stages(None, r, own=True, git=git) for r in recs]
        self.assertLessEqual(len(calls), 6, calls)              # one log, the main line, HEAD: never per report
        for loop, sha in zip(loops, shas):
            fix, running = loop[1], loop[4]
            self.assertEqual((fix["state"], running["state"]), ("ok", "ok"))
            self.assertIn(f"fix {shas.index(sha)}", fix["said"])
        self.assertIn("not in the code Rihmasto holds", loops[-1][1]["said"])
        self.assertEqual(loops[-1][3]["state"], "not_measured")

    def test_FR_PRF1_AC_10_whether_a_code_folder_has_tests_is_read_once_until_git_takes_a_change(self):
        from kernel import attach
        from kernel.checks import recommend

        repo = git_repo(self.tmp / "orders", {"README.md": "orders\n"})
        real = attach.git
        with (mock.patch("kernel.runner_record.chosen", return_value=None),
              mock.patch.object(attach, "git", side_effect=real) as listed):
            said = [recommend._no_tests(None, repo) for _ in range(3)]     # Health, its state, its next step
            self.assertEqual((said, listed.call_count), ([True, True, True], 1))
            (repo / "tests").mkdir()
            (repo / "tests" / "test_orders.py").write_text("import pytest\n\ndef test_x():\n    pass\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)   # git takes the change
            self.assertEqual((recommend._no_tests(None, repo), listed.call_count), (False, 2))


if __name__ == "__main__":
    unittest.main()
