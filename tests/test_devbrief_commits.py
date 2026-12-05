"""FR-DEV1-AC-8: the developer briefing lists the commits made outside a hooked session since the person's last look.

A team's repository on this machine is attached; commits are made with fixed dates: one before the window, one a
recorded Claude Code session covers (its start head to its end head), and one plain commit nobody's hook recorded.
The briefing's ``commits_outside`` lists only the plain one, with its task code, branch and whether main holds it,
counts it in ``by_harness`` as outside a session, and Ask Rihma's "what's next in development?" says it with the next
step (connect the session hooks). A project with no repository says not measured, with why and how.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from kernel import devask, devsessions  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.devbrief import briefing  # noqa: E402
from kernel.devbrief_commits import outside  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

DEV = {"person": "Dev Tester", "persona": "developer"}
SINCE = "2026-11-10T00:00:00Z"


def git(repo: Path, *args: str, at: str | None = None) -> str:
    env = dict(os.environ, GIT_AUTHOR_NAME="Dev Tester", GIT_AUTHOR_EMAIL="dev@example.invalid",
               GIT_COMMITTER_NAME="Dev Tester", GIT_COMMITTER_EMAIL="dev@example.invalid",
               **({"GIT_AUTHOR_DATE": at, "GIT_COMMITTER_DATE": at} if at else {}))
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env, check=True)
    return done.stdout.strip()


def commit(repo: Path, name: str, subject: str, at: str) -> str:
    (repo / name).write_text(subject + "\n", encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", subject, at=at)
    return git(repo, "rev-parse", "HEAD")


class DevbriefCommitsTest(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed for a repository")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-outside-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "loans"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.old = commit(self.repo, "a.txt", "T-001 the first loan screen", "2026-10-05T10:00:00+00:00")
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        self.p = attach(self.factory, "Tool store loans", repo=self.repo, **DEV)
        self.start = commit(self.repo, "b.txt", "T-002 a loan is returned", "2026-11-20T10:00:00+00:00")
        devsessions.record(self.p, harness="claude-code", event="start", session="s-1", head=self.start, **DEV)
        self.inside = commit(self.repo, "c.txt", "T-002 returned loans are counted", "2026-11-20T11:00:00+00:00")
        devsessions.record(self.p, harness="claude-code", event="end", session="s-1", head=self.inside, **DEV)
        git(self.repo, "checkout", "-q", "-b", "feature/late-fees")
        self.plain = commit(self.repo, "d.txt", "T-003 late fees are charged", "2026-11-21T09:00:00+00:00")

    def test_FR_DEV1_AC_8_a_plain_commit_is_listed_a_session_range_and_older_commits_are_not(self):
        before = len(self.p.ledger().records())
        out = outside(self.p, SINCE)
        self.assertTrue(out["measured"], out)
        shorts = [x["short"] for x in out["items"]]
        self.assertNotIn(self.old[:8], shorts)                 # before "since"
        self.assertNotIn(self.inside[:8], shorts)              # inside the recorded session's range
        self.assertIn(self.plain[:8], shorts)
        row = next(x for x in out["items"] if x["short"] == self.plain[:8])
        self.assertEqual((row["tasks"], row["branch"], row["on_main"], row["author"]),
                         (["T-003"], "feature/late-fees", False, "Dev Tester"))
        self.assertEqual(out["count"], len(out["items"]))
        self.assertEqual(len(self.p.ledger().records()), before)     # reading writes nothing

    def test_FR_DEV1_AC_8_the_briefing_and_ask_rihma_say_them_with_the_next_step(self):
        b = briefing(self.p, person="Dev Tester", persona="developer")
        self.assertIn(self.plain[:8], [x["short"] for x in b["commits_outside"]["items"]])
        self.assertEqual(b["by_harness"]["outside a session"], b["commits_outside"]["count"])
        said = devask.answer(self.factory, self.p, "what's next in development?", person="Dev Tester",
                             persona="developer")
        self.assertIn("were made outside a hooked session", said["answer"])
        self.assertIn(f"{self.plain[:8]} T-003 late fees are charged (T-003)", said["answer"])
        self.assertIn("connect your coding agent's session hooks", said["answer"])
        [prop] = said["propose"]
        self.assertEqual((prop["args"]["op"], prop["args"]["call"]["body"]["tool"]), ("ide_connect", "claude"))

    def test_FR_DEV1_AC_8_commits_rihmasto_s_own_kernel_made_are_not_outside_a_session(self):
        first = outside(self.p, SINCE)["count"]
        env = dict(os.environ, GIT_AUTHOR_NAME="Rihma kernel", GIT_AUTHOR_EMAIL="kernel@rihma.local",
                   GIT_COMMITTER_NAME="Rihma kernel", GIT_COMMITTER_EMAIL="kernel@rihma.local")
        (self.repo / "e.txt").write_text("kernel\n", encoding="utf-8")
        git(self.repo, "add", "e.txt")
        subprocess.run(["git", "commit", "-q", "-m", "Contract revision from the kernel"], cwd=self.repo, env=env,
                       check=True, capture_output=True)
        healed = dict(env, GIT_AUTHOR_NAME="Someone", GIT_AUTHOR_EMAIL="rihmasto@localhost.invalid")
        (self.repo / "f.txt").write_text("heal\n", encoding="utf-8")
        git(self.repo, "add", "f.txt")
        subprocess.run(["git", "commit", "-q", "-m", "A fix Rihmasto proposed"], cwd=self.repo, env=healed,
                       check=True, capture_output=True)
        kernel = git(self.repo, "rev-parse", "HEAD~1")
        healed_sha = git(self.repo, "rev-parse", "HEAD")
        out = outside(self.p, SINCE)
        shorts = [x["short"] for x in out["items"]]
        self.assertNotIn(kernel[:8], shorts)                                       # the kernel's own identity
        self.assertNotIn(healed_sha[:8], shorts)                                   # a fix Rihmasto committed
        self.assertIn(self.plain[:8], shorts)
        self.assertEqual(out["count"], first)

    def test_FR_DEV1_AC_8_a_project_rihmasto_built_with_no_outside_commit_counts_none(self):
        from acc_fakes import WEBHOOK, copy_home, pid_of

        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            factory = Factory(copy_home(self.tmp / "demo"))
            built = factory.project(pid_of(factory, WEBHOOK))
            out = outside(built, None)
            self.assertTrue(out["measured"], out)
            self.assertEqual((out["count"], out["items"]), (0, []))           # the scaffold is the kernel's own
            said = devask.answer(factory, built, "what's next in development?", person="Dev Tester",
                                 persona="developer")
            self.assertNotIn("outside a hooked session", said["answer"])

    def test_FR_DEV1_AC_8_no_repository_is_not_measured_with_why_and_how(self):
        bare = self.factory.new_project("A new idea with no code yet")
        out = outside(bare, SINCE)
        self.assertEqual((out["measured"], out["items"], out["count"]), (False, [], 0))
        self.assertIn("no repository on this machine", out["why"])
        self.assertTrue(out["how"])
        said = devask._outside_text(out)
        self.assertIn("not measured", said)


if __name__ == "__main__":
    unittest.main()
