"""kernel/machine_ssh.py, the review's fixes: every read keeps the memo, and no reason names where a machine is.

- the memo (C4) cannot be left out: ``run_remote``, ``run`` and ``fetch`` take ``factory`` as a required keyword,
  ``fetch`` skips a machine that is down unless a person asked and marks every try, and sftp reads have their own
  ``run_sftp`` doing the same;
- ``fetch`` takes the machine as a required keyword, and when its row has no address the mirror's own remote address
  is redacted, so a fetch's reason never keeps a host or an account name;
- ``redact`` also takes out the host names ssh prints from the person's own ssh config (an alias's HostName differs
  from the registered alias), and any dotted host name that is not part of a path.

No real ssh or sftp runs: a fake runner, or tests/fake_ssh.py as the pinned ssh for git's fetch.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import machine_git  # noqa: E402
from kernel import machine_ssh as ms  # noqa: E402
from kernel.remote_io import capped_runner  # noqa: E402
from kernel.store import Factory  # noqa: E402

GPU = {"name": "gpu", "reach": "ssh", "address": "me@gpu"}
FAKE = [sys.executable, str(Path(__file__).parent / "fake_ssh.py")]


class Runner:
    def __init__(self, code=0, out=b"", err=b"", raises=None):
        self.code, self.out, self.err, self.raises, self.calls = code, out, err, raises, []

    def __call__(self, argv, stdin, timeout):
        self.calls.append((argv, stdin, timeout))
        if self.raises is not None:
            raise self.raises
        return self.code, self.out, self.err


class RedactHostNamesTest(unittest.TestCase):
    def test_FR_MCH1_AC_2_redact_takes_out_the_host_name_ssh_resolved_from_an_alias(self):
        said = ["ssh: connect to host build01.corp.example port 22: Connection timed out",
                "Connection closed by gpu.corp.example port 22",
                "Authenticated to build01.corp.example ([10.1.2.3]:22) using \"publickey\".",
                "Connection closed by authenticating user admin build01.corp.example port 22 [preauth]",
                "Connection reset by build01 port 22",
                "Connection to build01.corp.example closed by remote host.",
                "ssh: Could not resolve hostname build01: Name or service not known",
                "kex_exchange_identification: Connection closed by remote host via relay.corp.example"]
        for text in said:
            out = ms.redact(text, GPU)
            for gone in ("build01", "corp.example", "10.1.2.3", "admin", "relay"):
                self.assertNotIn(gone, out, text)
        self.assertEqual(ms.redact("Connection closed by gpu.corp.example port 22", GPU),
                         "Connection closed by <gpu> port 22")
        self.assertEqual(ms.redact("ssh: connect to host build01.corp.example port 22: Connection timed out", GPU),
                         "ssh: connect to host <gpu> port 22: Connection timed out")
        self.assertIn("Connection reset by peer", ms.redact("read: Connection reset by peer", GPU))
        nameless = ms.redact("ssh: Could not resolve hostname gpu-box.lan: Name or service not known",
                             {"name": "machine"})
        self.assertNotIn("gpu-box", nameless)
        self.assertIn("Name or service not known", nameless)

    def test_FR_MCH1_AC_2_redact_takes_out_the_account_and_host_ssh_names_when_a_login_is_refused(self):
        said = ["admin@build01: Permission denied (publickey,password).",
                "admin@build01.corp.example: Permission denied (publickey).",
                "admin@10.1.2.3: Permission denied (publickey).",
                "Disconnected from authenticating user admin build01 port 22 [preauth]",
                "Received disconnect from build01 port 22:2: Too many authentication failures",
                "fatal: 'admin@build01:/srv/game' does not appear to be a git repository"]
        for machine in (GPU, {"name": "machine"}):
            for text in said:
                out = ms.redact(text, machine)
                for gone in ("build01", "corp.example", "10.1.2.3", "admin"):
                    self.assertNotIn(gone, out, text)
        self.assertEqual(ms.redact("admin@build01: Permission denied (publickey).", GPU),
                         "<user>@<host>: Permission denied (publickey).")
        self.assertEqual(ms.redact("see node_modules/@types/node and C:/work/@scope", GPU),
                         "see node_modules/@types/node and C:/work/@scope")

    def test_FR_MCH1_AC_2_redact_keeps_paths_file_names_and_versions(self):
        text = ("fatal: '/srv/app.git' does not appear to be a git repository; see README.md and "
                "C:/work/game.d/x, git version 2.43.0.windows.1, kernel.machine_ssh, https://example.com/x")
        out = ms.redact(text, GPU)
        for kept in ("'/srv/app.git'", "README.md", "C:/work/game.d/x", "2.43.0.windows.1", "kernel.machine_ssh"):
            self.assertIn(kept, out)
        self.assertNotIn("example.com", out, "a web address's host is a host too")


class FactoryRequiredTest(unittest.TestCase):
    def test_FR_MCH1_AC_5_the_memo_cannot_be_left_out_by_omission(self):
        with self.assertRaises(TypeError):
            ms.run_remote(GPU, "git status", runner=Runner())          # pylint: disable=missing-kwoa
        with self.assertRaises(TypeError):
            ms.run(GPU, "status", "/srv/app", runner=Runner())         # pylint: disable=missing-kwoa
        with self.assertRaises(TypeError):
            ms.fetch(Path("."), "upstream", machine=GPU)                # pylint: disable=missing-kwoa
        with self.assertRaises(TypeError):
            ms.fetch(Path("."), "upstream", factory=None)               # pylint: disable=missing-kwoa
        with self.assertRaises(TypeError):
            machine_git.fetch(Path("."), "upstream")                    # pylint: disable=missing-kwoa
        self.assertTrue(ms.run_remote(GPU, "git status", runner=Runner(out=b"x"), factory=None)["ok"])


class SftpTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"RIHMA_SFTP_PROGRAM": json.dumps(["sftp"])})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_MCH1_AC_2_an_sftp_batch_is_built_from_checked_lines_and_fed_on_stdin(self):
        runner = Runner(out=b"-rw-r--r-- 1 1000 1000 12 Dec  1 10:00 notes.md\n")
        got = ms.run_sftp(GPU, [("ls", "~/notes/inbox"), ("get", "/C:/Users/me/notes/a.md", "f0001.md")],
                          runner=runner, factory=None, timeout=60)
        argv, stdin, timeout = runner.calls[0]
        self.assertEqual(argv, ms.sftp_argv(GPU))
        self.assertEqual(stdin, b'ls -ln "notes/inbox"\nget "/C:/Users/me/notes/a.md" f0001.md\n')
        self.assertEqual(timeout, 60)
        self.assertTrue(got["ok"])
        self.assertIn(b"notes.md", got["out"])
        for bad in ([("ls", "!rm -rf x")], [("get", "a/*", "f1.md")], [("ls", "-x")], [("rm", "notes")],
                    [("get", "notes/a.md", "../x")], [("get", "notes/a.md", "C:\\tmp\\x")], [("get", "notes/a.md")],
                    [("ls", "a\nb")], []):
            with self.assertRaises(ms.RemoteRefused, msg=repr(bad)):
                ms.run_sftp(GPU, bad, runner=Runner(), factory=None, timeout=60)

    def test_FR_MCH1_AC_5_an_sftp_read_keeps_the_memo_classifies_and_redacts(self):
        slow = Runner(code=255, err=b"ssh: connect to host build01.corp.example port 22: Connection timed out\r\n"
                                    b"Connection closed")
        first = ms.run_sftp(GPU, [("ls", "notes")], runner=slow, factory=self.factory, timeout=60)
        self.assertEqual((first["verdict"], first["measured"]), ("timeout", False))
        self.assertNotIn("build01", first["why"])
        self.assertEqual(ms.seen(self.factory, "gpu")["verdict"], "timeout")
        other = Factory(self.factory.home, clock=self.clock)
        again = ms.run_sftp(GPU, [("ls", "notes")], runner=slow, factory=other, timeout=60)
        self.assertEqual((again["verdict"], len(slow.calls)), ("not_tried", 1))
        forced = ms.run_sftp(GPU, [("ls", "notes")], runner=Runner(out=b"x"), factory=other, force=True, timeout=60)
        self.assertTrue(forced["ok"])
        self.assertTrue(ms.seen(self.factory, "gpu")["ok"])
        big = ms.run_sftp(GPU, [("ls", "notes")], runner=Runner(out=b"x" * 11), factory=None, timeout=60, max_out=10)
        self.assertEqual((big["verdict"], big["measured"]), ("too_large", False))
        with mock.patch.dict(os.environ, {"RIHMA_SFTP_PROGRAM": ""}), mock.patch.object(ms.shutil, "which",
                                                                                         return_value=None):
            none = ms.run_sftp(GPU, [("ls", "notes")], factory=None, timeout=60)
        self.assertEqual((none["verdict"], none["measured"]), ("no_tool", False))

    def test_FR_MCH1_AC_2_the_default_runner_runs_in_the_folder_it_is_given(self):
        folder = self.tmp / "sftp-here"
        folder.mkdir()
        code, out, _ = capped_runner(1000, cwd=folder)([sys.executable, "-c", "import os; print(os.getcwd())"],
                                                       None, 30)
        self.assertEqual(Path(out.decode().strip()).resolve(), folder.resolve())


@unittest.skipIf(subprocess.run(["git", "--version"], capture_output=True).returncode != 0, "git is not installed")
class FetchTest(FactoryTestCase):
    def git(self, cwd, *args):
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=cwd,
                              capture_output=True, text=True, check=True).stdout.strip()

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "machines"
        work = self.root / "laptop" / "srv" / "game"
        work.mkdir(parents=True)
        self.git(work, "init", "-q", "-b", "main")
        (work / "README.md").write_text("# game\n", encoding="utf-8")
        self.git(work, "add", "README.md")
        self.git(work, "commit", "-q", "-m", "first")
        self.bare = self.tmp / "repo.git"
        self.bare.mkdir()
        self.git(self.bare, "init", "-q", "--bare")
        patcher = mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(FAKE), "FAKE_SSH_ROOT": str(self.root)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_MCH1_AC_5_a_fetch_whose_machine_row_has_no_address_keeps_no_host_or_user_in_its_reason(self):
        ms.configure_remote(self.bare, "upstream", "dana@sleepy:/srv/game")
        with self.assertRaises(ms.FetchFailed) as caught:
            ms.fetch(self.bare, "upstream", timeout=120, machine={"name": "nas"}, factory=None)
        self.assertEqual(caught.exception.verdict, "timeout")
        self.assertNotIn("sleepy", str(caught.exception))
        self.assertNotIn("dana", str(caught.exception))
        self.assertEqual(machine_git.who(self.bare, "upstream", {"name": "nas"})["address"], "dana@sleepy")
        ms.configure_remote(self.bare, "other", "ssh://dana@sleepy:2222/srv/game")
        self.assertEqual(machine_git.who(self.bare, "other", {"name": "nas"})["address"], "dana@sleepy")
        self.assertEqual(machine_git.who(self.bare, "upstream", GPU), GPU)

    def test_FR_MCH1_AC_5_a_fetch_keeps_the_memo_a_sleeping_machine_costs_one_timeout_and_a_person_can_force(self):
        sleepy = {"name": "sleepy", "address": "dana@sleepy"}
        ms.configure_remote(self.bare, "upstream", ms.git_url(sleepy, "/srv/game"))
        with self.assertRaises(ms.FetchFailed):
            ms.fetch(self.bare, "upstream", timeout=120, machine=sleepy, factory=self.factory)
        self.assertEqual(ms.seen(self.factory, "sleepy")["verdict"], "timeout")
        with mock.patch("kernel.adopt._run", side_effect=AssertionError("git ran")):
            with self.assertRaises(ms.FetchFailed) as caught:
                ms.fetch(self.bare, "upstream", timeout=120, machine=sleepy, factory=self.factory)
        self.assertEqual(caught.exception.verdict, "not_tried")
        self.assertIn("sleepy did not answer at", str(caught.exception))
        laptop = {"name": "sleepy", "address": "dana@laptop"}       # the same machine, awake again
        ms.configure_remote(self.bare, "upstream", ms.git_url(laptop, "/srv/game"))
        ms.fetch(self.bare, "upstream", timeout=120, machine=laptop, factory=self.factory, force=True)
        row = ms.seen(self.factory, "sleepy")
        self.assertEqual((row["ok"], row["verdict"]), (True, "ok"))


if __name__ == "__main__":
    unittest.main()
