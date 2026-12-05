"""kernel/machine_ssh.py: the one ssh builder every read of another machine goes through (C1-C4).

No real ssh runs here. A fake runner stands in for one remote command; tests/fake_ssh.py stands in for the ssh
program when git fetches (``RIHMA_SSH_PROGRAM``), mapping a machine to a folder of the test. The criteria named are
FR-MCH1's (its owning area adds them to the contract): AC-2, every read runs only fixed read-only commands in batch
mode with strict host keys and the path quoted; AC-5, a machine that does not answer is not measured, with one
timeout per machine across processes.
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

from kernel import machine_ssh as ms  # noqa: E402
from kernel import machines  # noqa: E402
from kernel.remote_io import capped_runner  # noqa: E402
from kernel.store import Factory  # noqa: E402

DANA = {"person": "Dana Example", "persona": "it"}
LAPTOP = {"name": "laptop", "reach": "ssh", "address": "dana@laptop.lan", "os": "windows", "aliases": ["lap"]}
FAKE = [sys.executable, str(Path(__file__).parent / "fake_ssh.py")]

# What a machine prints, in its own words (Windows OpenSSH with cmd.exe or PowerShell, and Linux).
THERE = {
    "no_git_there": ["'git' is not recognized as an internal or external command,\r\noperable program or batch file.",
                     "git : The term 'git' is not recognized as the name of a cmdlet",
                     "bash: line 1: git: command not found"],
    "not_found_there": ["fatal: cannot change to 'C:/work/gone': No such file or directory",
                        "fatal: cannot change to '/srv/gone': No such file or directory"],
    "not_git_there": ["fatal: not a git repository (or any of the parent directories): .git"],
    "not_trusted_there": ["fatal: detected dubious ownership in repository at 'C:/work/game'"],
}


class Runner:
    """A fake for one remote command: records the argv and stdin, answers (code, out, err) or raises."""

    def __init__(self, code=0, out=b"", err=b"", raises=None):
        self.code, self.out, self.err, self.raises, self.calls = code, out, err, raises, []

    def __call__(self, argv, stdin, timeout):
        self.calls.append((argv, stdin, timeout))
        if self.raises is not None:
            raise self.raises
        return self.code, self.out, self.err


class PathsAndArgvTest(unittest.TestCase):
    def test_FR_MCH1_AC_2_reading_a_machine_runs_only_fixed_read_only_git_commands_in_batch_mode_with_the_path_quoted(
            self):
        argv = ms.argv(LAPTOP, "status", "C:\\work\\game")
        self.assertEqual(argv[-2:-1], ["dana@laptop.lan"])
        self.assertEqual(argv[-3], "--", "the address follows --")
        self.assertIn("-v", argv[:3], "the status runs with -v, so session_reset is told apart")
        opts = argv[argv.index("-o"):argv.index("--")]
        for need in ("BatchMode=yes", "StrictHostKeyChecking=yes", "UpdateHostKeys=no", "ConnectTimeout=10",
                     "ForwardAgent=no", "ForwardX11=no", "ClearAllForwardings=yes", "PermitLocalCommand=no",
                     "RequestTTY=no", "ControlMaster=no", "ControlPath=none"):
            self.assertIn(need, opts)
        self.assertFalse(any("LogLevel" in o for o in opts), "no LogLevel: it hides what -v must show (C2)")
        self.assertTrue(argv[-1].startswith("git --no-optional-locks"))
        self.assertIn('-C "C:/work/game" status --porcelain=v2 --branch -z', argv[-1])
        self.assertEqual(ms.argv(LAPTOP, "probe", "~/work/app")[-1],
                         'git -C "work/app" rev-parse --is-inside-work-tree --show-toplevel')
        self.assertNotIn("-v", ms.argv(LAPTOP, "origin", "/srv/app")[:3])
        with self.assertRaises(ms.RemoteRefused):
            ms.argv(LAPTOP, "push", "/srv/app")
        with self.assertRaises(ms.RemoteRefused):
            ms.argv({"name": "evil", "address": "-oProxyCommand=x"}, "probe", "/srv/app")

    def test_FR_MCH1_AC_2_every_path_character_a_shell_reads_is_refused_with_why(self):
        for char in "\"'$`%!^&|;<>()*?[]{}#":
            with self.assertRaises(ms.RemoteRefused, msg=char) as caught:
                ms.remote_path(f"/srv/app{char}x")
            self.assertIn(char, str(caught.exception))
        for bad in ("", "-rf", "/srv/../etc", "/srv/a\nb", "x" * 301, "C:", "/srv//app"):
            with self.assertRaises(ms.RemoteRefused, msg=bad):
                ms.remote_path(bad)
        self.assertEqual(ms.remote_path("C:\\work\\my game"), "C:/work/my game")
        self.assertEqual(ms.remote_path("~/työ/peli"), "~/työ/peli")
        self.assertEqual(ms.quoted("~/work/app"), '"work/app"')

    def test_FR_MCH1_AC_2_a_one_letter_host_is_refused_for_git_and_the_url_names_no_option(self):
        self.assertEqual(ms.git_url(LAPTOP, "C:/work/game"), "dana@laptop.lan:C:/work/game")
        self.assertEqual(ms.git_url(LAPTOP, "~/work/app"), "dana@laptop.lan:work/app")
        with self.assertRaises(ms.RemoteRefused):
            ms.git_url({"name": "c", "address": "dana@c"}, "/srv/app")

    def test_FR_MCH1_AC_2_a_remote_command_is_one_line_never_an_option(self):
        for remote in ("-oProxyCommand=x", "git status\nrm -rf ~", "a\0b", ""):
            with self.assertRaises(ms.RemoteRefused, msg=repr(remote)):
                ms.ssh_argv(LAPTOP, remote)

    def test_FR_MCH1_AC_2_sftp_paths_and_argv_follow_the_same_rules(self):
        with mock.patch.dict(os.environ, {"RIHMA_SFTP_PROGRAM": json.dumps(["sftp"])}):
            argv = ms.sftp_argv(LAPTOP)
        self.assertEqual(argv[0], "sftp")
        self.assertEqual(argv[-2:], ["--", "dana@laptop.lan"])
        self.assertEqual(argv[1:3], ["-b", "-"])
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertEqual(ms.sftp_path("~/notes/inbox"), "notes/inbox")
        self.assertEqual(ms.sftp_path("/C:/Users/dana/notes (old)"), "/C:/Users/dana/notes (old)")
        for bad in ("!rm -rf x", "notes/*", "a\\b", 'a"b', "-x", "a/../b", "a\nb", "a?b"):
            with self.assertRaises(ms.RemoteRefused, msg=bad):
                ms.sftp_path(bad)

    def test_FR_MCH1_AC_2_ssh_command_quotes_each_word_and_git_env_pins_it_over_the_persons_own(self):
        with mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(["C:\\Program Files\\Git\\usr\\bin\\ssh.exe"]),
                                          "GIT_SSH_COMMAND": "ssh", "GIT_SSH": "x"}):
            cmd = ms.ssh_command()
            self.assertTrue(cmd.startswith("'C:/Program Files/Git/usr/bin/ssh.exe' '-o' 'BatchMode=yes'"), cmd)
            env = ms.git_env()
        self.assertEqual(env["GIT_SSH_COMMAND"], cmd)
        self.assertNotIn("GIT_SSH", env)
        self.assertEqual(env["GIT_SSH_VARIANT"], "ssh")
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        with mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(["/opt/it's/ssh"])}):
            with self.assertRaises(ms.RemoteRefused):
                ms.ssh_command()

    def test_FR_MCH1_AC_2_redact_takes_out_the_address_its_user_and_host_ips_and_key_paths(self):
        text = ("debug1: Connecting to laptop.lan [10.0.0.5] port 22.\n"
                "dana@laptop.lan: Permission denied (publickey) from 192.168.1.20 and fe80::1 "
                "using /home/dana/.ssh/id_ed25519 via lap")
        out = ms.redact(text, LAPTOP)
        for gone in ("laptop.lan", "10.0.0.5", "192.168.1.20", "fe80::1", "dana", ".ssh", "debug1", " lap"):
            self.assertNotIn(gone, out)
        self.assertIn("Permission denied", out)
        self.assertLessEqual(len(ms.redact("word " * 200, LAPTOP)), ms.WHY_MAX + 2)

    def test_FR_MCH1_AC_2_only_registered_ssh_machines_are_read_and_who_may_use_one(self):
        self.assertTrue(ms.may_use("developer") and ms.may_use("it"))
        self.assertFalse(ms.may_use("business_owner"))


class VerdictTest(unittest.TestCase):
    def run_one(self, what="status", path="C:/work/game", **runner):
        return ms.run(LAPTOP, what, path, runner=Runner(**runner), factory=None)

    def test_FR_MCH1_AC_2_the_output_is_capped_checked_and_never_parsed_loosely(self):
        big = ms.run_remote(LAPTOP, 'git -C "/srv/app" status', runner=Runner(out=b"x" * 11), max_out=10,
                            factory=None)
        self.assertEqual((big["verdict"], big["measured"], big["out"]), ("too_large", False, b""))
        loose = self.run_one(out=b"1 .M N... 100644 100644 100644 a b src/x.py\n")
        self.assertEqual((loose["verdict"], loose["measured"]), ("unreadable_there", False))
        good = self.run_one(out=b"# branch.oid abc\0# branch.head main\0? notes.txt\0")
        self.assertTrue(good["ok"])
        self.assertIn(b"# branch.head main", good["out"])
        top = self.run_one("probe", out=b"true\nC:/work/game\n")
        self.assertTrue(top["ok"], top)
        inner = self.run_one("probe", path="C:/work/game/src", out=b"true\nC:/work/game\n")
        self.assertEqual((inner["verdict"], inner["ok"]), ("not_top_there", False))
        home = self.run_one("probe", path="~/work/app", out=b"true\n/home/dana/work/app\n")
        self.assertTrue(home["ok"])

    def test_FR_MCH1_AC_5_a_timeout_and_a_connection_failure_are_verdicts_never_a_hang_or_a_failure(self):
        slow = self.run_one(raises=subprocess.TimeoutExpired(["ssh"], 60))
        self.assertEqual((slow["verdict"], slow["measured"], slow["answered"]), ("timeout", False, False))
        self.assertNotIn("laptop.lan", slow["why"])
        reset = self.run_one(code=255, err=b"debug1: Authenticated to laptop.lan ([10.0.0.5]:22).\n"
                                           b"Connection closed by 10.0.0.5 port 22")
        self.assertEqual(reset["verdict"], "session_reset")
        self.assertNotIn("10.0.0.5", reset["why"])
        dns = self.run_one(code=255, err=b"ssh: Could not resolve hostname laptop.lan: Name or service not known")
        self.assertEqual(dns["verdict"], "dns")
        self.assertIn("ConnectTimeout", " ".join(ms.SSH_OPTS))
        gone = self.run_one(raises=FileNotFoundError("ssh"))
        self.assertEqual(gone["verdict"], "no_tool")

    def test_FR_MCH1_AC_2_what_the_machine_says_is_classified_for_windows_and_linux(self):
        for verdict, samples in THERE.items():
            for err in samples:
                got = self.run_one(code=1 if "not recognized" in err else 128, err=err.encode())
                self.assertEqual(got["verdict"], verdict, err)
                self.assertTrue(got["measured"], err)
                self.assertTrue(ms.fix(verdict, "windows", path="C:/work/game"))
        self.assertIn("safe.directory C:/work/game", ms.fix("not_trusted_there", path="C:/work/game")[0])
        self.assertEqual(self.run_one(code=2, err=b"something else")["verdict"], "remote_error")
        # exit 255 is ssh's own: a "No such file" from -v debug lines is not the folder
        self.assertEqual(ms.classify(255, "debug1: identity file /x/.ssh/id_rsa: No such file or directory\n"
                                          "Permission denied (publickey)."), "auth_denied")

    def test_FR_MCH1_AC_2_a_fetch_that_fails_on_a_quoted_path_after_a_good_probe_is_remote_shell(self):
        for err in ("fatal: ''C:/work/game'' does not appear to be a git repository\n"
                    "fatal: Could not read from remote repository.",
                    "'git-upload-pack' is not recognized as an internal or external command",
                    "The filename, directory name, or volume label syntax is incorrect."):
            self.assertEqual(ms.classify(128, err, fetch=True), "remote_shell", err)
        self.assertEqual(ms.classify(128, "ssh: connect to host x port 22: Connection timed out\r\n"
                                          "fatal: Could not read from remote repository.", fetch=True), "timeout")
        self.assertEqual(ms.classify(128, "fatal: '/srv/gone' does not appear to be a git repository", fetch=True),
                         "not_git_there")
        self.assertIn("DefaultShell", ms.fix("remote_shell", "windows")[0])
        self.assertEqual(ms.fix("host_key", "linux", "dana@laptop.lan")[0][:24], "Connect once by hand fro")

    def test_FR_MCH1_AC_2_a_development_probe_goes_on_stdin_through_the_same_builder(self):
        runner = Runner(out=b'{"events": []}')
        got = ms.run_remote(LAPTOP, "python3 -I -", stdin=b"print(1)", runner=runner, timeout=25,
                            factory=None)
        argv, stdin, timeout = runner.calls[0]
        self.assertEqual((argv[-1], stdin, timeout), ("python3 -I -", b"print(1)", 25))
        self.assertNotIn("-v", argv[:3])
        self.assertTrue(got["ok"])


class CappedRunnerTest(unittest.TestCase):
    def test_FR_MCH1_AC_2_the_default_runner_caps_output_feeds_stdin_and_stops_at_the_timeout(self):
        run = capped_runner(1000)
        code, out, _ = run([sys.executable, "-c", "import sys; sys.stdout.write('x' * 50000)"], None, 30)
        self.assertEqual((code, len(out)), (0, 1001))
        code, out, _ = run([sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"], b"abc", 30)
        self.assertEqual(out.strip(), b"ABC")
        code, out, _ = run([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], None, 30)
        self.assertEqual(out.strip(), b"''", "stdin is closed unless input is given")
        with self.assertRaises(subprocess.TimeoutExpired):
            run([sys.executable, "-c", "import time; time.sleep(30)"], None, 0.5)


class SeenTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        machines.add(self.factory, dict(LAPTOP), **DANA)
        machines.add(self.factory, {"name": "phone", "reach": "hand"}, **DANA)
        machines.add(self.factory, {"name": "front", "reach": "https", "address": "https://front.example.com"}, **DANA)

    def test_FR_MCH1_AC_2_only_registered_ssh_machines_with_an_address_are_read(self):
        self.assertEqual(ms.machine_for_read(self.factory, "laptop")["name"], "laptop")
        for name, words in (("nope", "register it"), ("phone", "ask the agent there"), ("front", "https front")):
            with self.assertRaises(ms.RemoteRefused) as caught:
                ms.machine_for_read(self.factory, name)
            self.assertIn(words, str(caught.exception))

    def test_FR_MCH1_AC_5_a_sleeping_machine_costs_one_timeout_across_processes_and_a_person_can_force_a_try(self):
        self.assertEqual(ms.seen(self.factory, "laptop"), {})
        self.assertFalse((self.factory.home / "_factory").exists() and
                         (self.factory.project("_factory").path(ms.SEEN)).exists(), "reading created nothing")
        slow = Runner(raises=subprocess.TimeoutExpired(["ssh"], 60))
        first = ms.run_remote(LAPTOP, "git -C \"/srv/app\" status", runner=slow, factory=self.factory)
        self.assertEqual(first["verdict"], "timeout")
        other = Factory(self.factory.home, clock=self.clock)       # another process reads the same record
        self.assertTrue(ms.down(other, "laptop"))
        again = ms.run_remote(LAPTOP, "git -C \"/srv/app\" status", runner=slow, factory=other)
        self.assertEqual((again["verdict"], again["measured"], len(slow.calls)), ("not_tried", False, 1))
        self.assertIn(f"laptop did not answer at {first['tried']}", again["why"])
        forced = ms.run_remote(LAPTOP, "git -C \"/srv/app\" status", runner=Runner(out=b"ok"), factory=other,
                               force=True)
        self.assertTrue(forced["ok"])
        row = ms.seen(self.factory, "laptop")
        self.assertEqual((row["ok"], row["verdict"], row["at"]), (True, "ok", row["tried"]))
        slow2 = Runner(raises=subprocess.TimeoutExpired(["ssh"], 60))
        ms.run_remote(LAPTOP, "git -C \"/srv/app\" status", runner=slow2, factory=self.factory)
        self.clock.advance(seconds=ms.DOWN_S + 1)
        self.assertFalse(ms.down(self.factory, "laptop"), "tried again after the memo's minute")
        last = ms.seen(self.factory, "laptop")
        self.assertEqual((last["ok"], last["at"]), (False, row["at"]), "last seen stays the last answer")
        record = (self.factory.project("_factory").path(ms.SEEN)).read_text(encoding="utf-8")
        self.assertNotIn("laptop.lan", record)
        self.assertNotIn("dana", record)


@unittest.skipIf(subprocess.run(["git", "--version"], capture_output=True).returncode != 0, "git is not installed")
class FetchOverFakeSshTest(FactoryTestCase):
    """git fetches from a "machine" (a folder of the test) through tests/fake_ssh.py as the pinned ssh command."""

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
        self.head = self.git(work, "rev-parse", "HEAD")
        self.bare = self.tmp / "repo.git"
        self.bare.mkdir()
        self.git(self.bare, "init", "-q", "--bare")
        env = {"RIHMA_SSH_PROGRAM": json.dumps(FAKE), "FAKE_SSH_ROOT": str(self.root)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_MCH1_AC_2_a_fetch_runs_git_upload_pack_through_the_pinned_ssh_into_a_fetch_only_remote(self):
        machine = {"name": "laptop", "address": "dana@laptop"}
        ms.configure_remote(self.bare, "upstream", ms.git_url(machine, "/srv/game"))
        cfg = {k: self.git(self.bare, "config", "--get", k) for k in (
            "remote.upstream.url", "remote.upstream.uploadpack", "remote.upstream.tagOpt", "protocol.allow",
            "protocol.ssh.allow")}
        self.assertEqual(cfg, {"remote.upstream.url": "dana@laptop:/srv/game", "remote.upstream.uploadpack":
                               "git upload-pack", "remote.upstream.tagOpt": "--no-tags", "protocol.allow": "never",
                               "protocol.ssh.allow": "always"})
        self.assertIn("BatchMode=yes", self.git(self.bare, "config", "--get", "core.sshCommand"))
        self.assertNotIn("://", self.git(self.bare, "config", "--get", "remote.upstream.pushurl")[:5])
        ms.fetch(self.bare, "upstream", timeout=120, machine=machine, factory=None)
        self.assertEqual(self.git(self.bare, "rev-parse", "refs/remotes/upstream/main"), self.head)
        probe = ms.run(machine, "probe", "/srv/game", factory=None)
        self.assertTrue(probe["ok"], probe)
        status = ms.run(machine, "status", "/srv/game", factory=None)
        self.assertTrue(status["ok"], status)
        self.assertIn(b"# branch.head main", status["out"])

    def test_FR_MCH1_AC_5_a_machine_that_does_not_answer_fails_the_fetch_with_its_verdict_and_no_address(self):
        machine = {"name": "sleepy", "address": "dana@sleepy"}
        ms.configure_remote(self.bare, "upstream", ms.git_url(machine, "/srv/game"))
        with self.assertRaises(ms.FetchFailed) as caught:
            ms.fetch(self.bare, "upstream", timeout=120, machine=machine, factory=None)
        self.assertEqual(caught.exception.verdict, "timeout")
        self.assertNotIn("dana@sleepy", str(caught.exception))
        with self.assertRaises(ms.RemoteRefused):
            ms.fetch(self.bare, "dana@laptop:/srv/game", timeout=5, machine=machine, factory=None)
        nogit = ms.run({"name": "nogit", "address": "nogit"}, "probe", "/srv/game", factory=None)
        self.assertEqual((nogit["verdict"], nogit["measured"]), ("no_git_there", True))


if __name__ == "__main__":
    unittest.main()
