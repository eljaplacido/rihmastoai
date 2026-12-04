"""FR-AUM1-AC-14: a CI run and a git hook traced like an automation's run (kernel/ci_run_trace.py,
kernel/hook_trace.py, routed by kernel/automation_trace.py), and Ask Rihma's traces of them. The fixture is
tests/automation_fixture.py; every repository, run and commit is made up."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON  # noqa: E402
from test_automation_map import World  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, automation_trace, hook_trace  # noqa: E402
from kernel import automation_map as amap  # noqa: E402
from kernel import ci_run_history as hist  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

URL = "https://github.com/example/loans/actions/runs/4711"
RUN = {"id": 4711, "name": "CI", "workflow": "CI", "status": "completed", "conclusion": "failure",
       "commit": "abc1234", "at": "2026-11-20T08:00:00Z", "event": "push", "branch": "main", "url": URL}


class CiTraceTest(World):
    def kept(self, **row):
        hist.keep(self.loans, [dict(RUN, **row)])
        return f"ci:{self.loans.pid}:{row.get('id', RUN['id'])}"

    def test_FR_AUM1_AC_14_a_ci_run_is_traced_from_its_kept_history_with_event_commit_and_page(self):
        run = self.kept()
        t = automation_trace.trace(self.factory, run)
        self.assertEqual((t["kind"], t["said"], t["url"], t["project"]), ("ci", "failed", URL, self.loans.pid))
        text = " | ".join(s["text"] for s in t["steps"])
        self.assertIn("the workflow .github/workflows/ci.yml", text)
        self.assertIn("What fired it: push on main", text)
        self.assertIn("Commit: abc1234", text)
        self.assertIn("Output: the log is kept on GitHub", text)
        self.assertIn("GitHub's cloud runner", text)
        self.assertIn("open the run for its failing job", t["steps"][-1]["text"])    # no CI check result yet
        cstore.enable(self.loans, "ci", person=PERSON, persona="developer", config={"repo": "example/loans"})
        cstore.record(self.loans, "ci", cstore.enabled(self.loans)["ci"],
                      {"verdict": "failed", "summary": "CI failed on abc1234", "evidence": [URL]}, person=PERSON,
                      persona="developer", via="schedule")
        t = automation_trace.trace(self.factory, run)
        self.assertIn("The automatic checks on GitHub are failing", t["steps"][-1]["text"])   # Health's cause
        self.assertIn("Health's CI check (ci)", " ".join(s["text"] for s in t["steps"]))
        ok = automation_trace.trace(self.factory, self.kept(id=4712, conclusion="success", at="2026-11-21T08:00:00Z"))
        self.assertEqual((ok["said"], ok["steps"][-1]["text"]), ("passed", "Nothing to do: it ran as it should"))

    def test_FR_AUM1_AC_14_an_unknown_ci_run_or_hook_is_a_key_error(self):
        with self.assertRaises(KeyError):
            automation_trace.trace(self.factory, f"ci:{self.loans.pid}:999")
        with self.assertRaises(KeyError):
            automation_trace.trace(self.factory, f"{self.loans.pid}:hook:main:post-merge")
        with self.assertRaises(KeyError):
            hook_trace.parse("loans:hook:")

    def test_FR_AUM1_AC_14_ask_rihma_traces_the_last_ci_run_of_a_workflow(self):
        self.kept()
        out = assistant.ask(self.factory, "trace the last CI run of CI on Loans", persona="developer",
                            project_id=self.loans.pid)
        self.assertIn(f"ci:{self.loans.pid}:4711", out["answer"])
        self.assertIn("Outcome: failed", out["answer"])
        self.assertIn("Next:", out["answer"])


class HookTraceTest(World):
    def hook(self, name: str, text: str) -> Path:
        path = self.w["repo"] / ".git" / "hooks" / name
        path.write_text(text, encoding="utf-8", newline="\n")
        os.utime(path, (946684800, 946684800))           # changed in 2000: every commit since is a run
        amap.clear_cache()
        return path

    def test_FR_AUM1_AC_14_a_pre_commit_hooks_runs_are_inferred_from_the_commits_since_it_changed(self):
        self.hook("pre-commit", "#!/bin/sh\n# husky\nnpx lint-staged\n")
        t = automation_trace.trace(self.factory, f"{self.loans.pid}:hook:main:pre-commit")
        text = " | ".join(s["text"] for s in t["steps"])
        self.assertEqual((t["kind"], t["said"], t["approximate"]), ("hook", "passed (inferred)", True))
        self.assertIn("made by husky", text)
        self.assertIn("What fires it: git, before each commit is made", text)
        self.assertIn("inferred: a commit that exists passed pre-commit; a refused commit leaves no trace", text)
        self.assertEqual(t["actions"]["folder"], str(self.w["repo"].resolve()))
        self.assertIsNone(t["record"])

    def test_FR_AUM1_AC_14_a_post_hooks_result_is_not_recorded_and_nothing_says_it_failed(self):
        self.hook("post-merge", "#!/bin/sh\ngit lfs post-merge \"$@\"\n")
        t = automation_trace.trace(self.factory, f"{self.loans.pid}:hook:main:post-merge")
        self.assertEqual((t["said"], t["tone"]), ("not recorded", "nm"))
        self.assertIn("made by git-lfs", t["steps"][0]["text"])
        self.assertIn("its result is not recorded", t["steps"][3]["text"])
        self.assertIn("git does not record post-merge's result", t["steps"][-1]["text"])
        self.assertEqual(hook_trace.maker("#!/bin/sh\n# File generated by pre-commit: https://pre-commit.com\n"),
                         "pre-commit")
        self.assertEqual(hook_trace.maker("#!/bin/sh\necho hi\n"), "a script of its own")

    def test_FR_AUM1_AC_14_ask_rihma_traces_the_pre_commit_hook_on_a_project(self):
        self.hook("pre-commit", "#!/bin/sh\nexit 0\n")
        out = assistant.ask(self.factory, "trace the pre-commit hook on Loans", persona="developer",
                            project_id=self.loans.pid)
        self.assertIn("Git hook pre-commit (main)", out["answer"])
        self.assertIn("passed (inferred)", out["answer"])

    def test_FR_AUM1_AC_14_hook_trace_rejects_non_hex_sha_and_git_flag_injection(self):
        self.hook("pre-commit", "#!/bin/sh\nexit 0\n")
        evil = Path(self.tmp) / "pwned.txt"
        for bad in (f"--output={evil}", "-n", "HEAD", "abc", "g" * 8, "", "a" * 65):
            with self.assertRaises(KeyError, msg=bad):
                hook_trace.parse(f"{self.loans.pid}:hook:main:pre-commit@{bad}")
        with self.assertRaises(KeyError):
            automation_trace.trace(self.factory, f"{self.loans.pid}:hook:main:pre-commit@--output={evil}")
        self.assertFalse(evil.exists(), "git flag injection wrote a file on disk")
        valid = hook_trace.parse(f"{self.loans.pid}:hook:main:pre-commit@abc1234")
        self.assertEqual(valid, (self.loans.pid, "main", "pre-commit", "abc1234"))


class TraceRouteTest(CockpitTestCase):
    def test_FR_AUM1_AC_14_the_trace_route_answers_a_ci_run_and_404s_an_unknown_one(self):
        p = self.new(title="Shop")
        hist.keep(p, [dict(RUN, conclusion="success")])
        status, out, _ = self.call("GET", f"/api/automations/trace?run=ci:{p.pid}:4711")
        self.assertEqual((status, out["kind"], out["url"]), (200, "ci", URL), out)
        status, out, _ = self.call("GET", f"/api/automations/trace?run=ci:{p.pid}:1")
        self.assertEqual(status, 404, out)
        evil = Path(self.tmp) / "route_pwned.txt"
        status, out, _ = self.call("GET", f"/api/automations/trace?run={p.pid}:hook:main:pre-commit@--output={evil}")
        self.assertEqual(status, 404, out)
        self.assertFalse(evil.exists())
