"""kernel/gh_run.py: the GitHub command line as the person's own sign-in (C13). No real gh runs: RUNNER["gh"] is a
fake that records the argv, stdin and environment it was given. The criterion named is the cloud agents' area's
(FR-CLD1-AC-4: every gh read runs with prompts off, stdin closed and no token from the environment, and the
repository is one argument that cannot be read as an option)."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from kernel import gh_run, reach  # noqa: E402


class FakeGh:
    def __init__(self, code=0, out=b"[]", err=b"", raises=None):
        self.code, self.out, self.err, self.raises, self.calls = code, out, err, raises, []

    def __call__(self, argv, timeout, stdin, env):
        self.calls.append({"argv": argv, "timeout": timeout, "stdin": stdin, "env": env})
        if self.raises is not None:
            raise self.raises
        return self.code, self.out, self.err


class GhRunTest(unittest.TestCase):
    def use(self, fake):
        patcher = mock.patch.dict(gh_run.RUNNER, {"gh": fake})
        patcher.start()
        self.addCleanup(patcher.stop)
        return fake

    def test_FR_CLD1_AC_4_every_gh_call_drops_the_environments_tokens_and_never_prompts(self):
        fake = self.use(FakeGh(out=b'[{"number": 12}]'))
        with mock.patch.dict(os.environ, {"GH_TOKEN": "ghp_env", "GITHUB_TOKEN": "ci-token", "GH_HOST": "x",
                                          "GH_ENTERPRISE_TOKEN": "e", "GH_REPO": "evil/repo", "PATH": "p"}):
            got = gh_run.run(["pr", "list", gh_run.repo_arg("owner/webshop"), "--json", "number"])
        self.assertEqual((got["verdict"], got["measured"], got["out"]), ("ok", True, '[{"number": 12}]'))
        call = fake.calls[0]
        self.assertEqual(call["argv"], ["gh", "pr", "list", "--repo=owner/webshop", "--json", "number"])
        self.assertIsNone(call["stdin"])
        self.assertEqual(call["timeout"], gh_run.TIMEOUT)
        for gone in gh_run.ENV_DROP:
            self.assertNotIn(gone, call["env"])
        self.assertEqual((call["env"]["GH_PROMPT_DISABLED"], call["env"]["GH_PAGER"], call["env"]["PATH"]),
                         ("1", "", "p"))

    def test_FR_CLD1_AC_4_a_repository_is_one_argument_never_an_option(self):
        self.assertEqual(gh_run.repo_arg("owner/web.shop"), "--repo=owner/web.shop")
        for bad in ("-R/evil", "owner/-x", ".x/y", "owner/.hidden", "owner", "a/b/c", "owner/x y", "o/..", ""):
            with self.assertRaises(gh_run.GhRefused, msg=bad):
                gh_run.repo_arg(bad)

    def test_FR_CLD1_AC_4_a_value_from_outside_is_never_read_as_an_option(self):
        for bad in ("--web", "-R", "--jq=.token", "", None, *("a" + chr(c) + "b" for c in (10, 13, 0, 27))):
            with self.assertRaises(gh_run.GhRefused, msg=repr(bad)):
                gh_run.value(bad, "a branch")
        self.assertEqual(gh_run.value("feature/web-shop", "a branch"), "feature/web-shop")
        fake = self.use(FakeGh(out=b"{}"))
        with self.assertRaises(gh_run.GhRefused):
            gh_run.run(["pr", "view", gh_run.repo_arg("owner/webshop")], values=["--web"])
        self.assertEqual(fake.calls, [], "nothing ran")
        gh_run.run(["pr", "view", gh_run.repo_arg("owner/webshop"), "--json", "title"], values=["12"])
        self.assertEqual(fake.calls[-1]["argv"],
                         ["gh", "pr", "view", "--repo=owner/webshop", "--json", "title", "--", "12"])
        gh_run.run(["repo", "clone"], values=["owner/webshop"])
        self.assertEqual(fake.calls[-1]["argv"], ["gh", "repo", "clone", "owner/webshop"],
                         "no '--' where gh passes what follows it to git")

    def test_FR_CLD1_AC_4_a_timeout_too_much_output_or_no_gh_is_not_measured_never_a_failure(self):
        self.use(FakeGh(raises=subprocess.TimeoutExpired(["gh"], 30)))
        self.assertEqual(gh_run.run(["auth", "status"])["verdict"], "timeout")
        self.use(FakeGh(out=b"x" * 11))
        self.assertEqual(gh_run.run(["api", "user"], max_out=10)["verdict"], "too_large")
        self.use(FakeGh(raises=FileNotFoundError("gh")))
        got = gh_run.run(["auth", "status"])
        self.assertEqual((got["verdict"], got["measured"]), ("no_tool", False))
        fake = self.use(FakeGh(code=1, err=b"HTTP 404: Not Found"))
        got = gh_run.run(["api", "repos/owner/webshop"], stdin=b"body")
        self.assertEqual((got["verdict"], got["measured"], got["err"]), ("failed", True, "HTTP 404: Not Found"))
        self.assertEqual(fake.calls[0]["stdin"], b"body")

    def test_FR_CLD1_AC_4_the_doctors_github_test_runs_through_it(self):
        fake = self.use(FakeGh(code=1, err=b"You are not logged into any GitHub hosts."))
        with mock.patch.object(reach.shutil, "which", return_value="gh"):
            self.assertEqual(reach.test_gh(), "gh_signed_out")
        self.assertEqual(fake.calls[0]["argv"], ["gh", "auth", "status"])
        self.assertNotIn("GITHUB_TOKEN", fake.calls[0]["env"])
        self.use(FakeGh(code=0))
        with mock.patch.object(reach.shutil, "which", return_value="gh"):
            self.assertEqual(reach.test_gh(), "ok")


if __name__ == "__main__":
    unittest.main()
