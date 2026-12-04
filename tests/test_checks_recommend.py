"""A project whose code is only in Rihmasto's own repository (no working copy here yet) is offered only the checks
that can measure it: the test suite and the dependency audit wait, with why, when its files hold nothing they could
read (FR-CHK1, SW-health-7).

The fixtures are generic: a small repository made in a temporary folder, cloned bare into a new project.
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel.checks import recommend  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.console import workspace  # noqa: E402


class BareRepoTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def project(self, files, title="Site"):
        p = self.new(title=title)
        if files is None:                   # a repository with no commit: nothing to read
            subprocess.run(["git", "init", "-q", "--bare", str(p.path("repo.git"))], check=True, capture_output=True)
            return p
        src = git_repo(self.tmp / ("src-" + title.lower()), files)
        subprocess.run(["git", "clone", "-q", "--bare", str(src), str(p.path("repo.git"))], check=True,
                       capture_output=True)
        return p

    def rec(self, p):
        self.assertEqual(workspace(p)["kind"], "working_copy")
        self.assertFalse(workspace(p)["exists"], "no working copy is made by reading the recommendation")
        return recommend.for_project(p, cstore.enabled(p))

    def test_FR_CHK1_AC_11_code_only_in_its_own_repository_with_nothing_to_test_or_audit_waits(self):
        p = self.project({"index.html": "<h1>Hi</h1>\n"})
        rec = self.rec(p)
        why = {w["kind"]: w["why"] for w in rec["waiting"]}
        self.assertNotIn("tests", rec["ready"])
        self.assertNotIn("dependencies", rec["ready"])
        self.assertIn("lockfile", why["dependencies"])
        self.assertIn("test", why["tests"])
        self.assertIn("ci", rec["ready"])                               # a check that can measure it stays ready
        self.assertFalse(Path(workspace(p)["path"]).exists(), "nothing was cloned to say so")

    def test_FR_CHK1_AC_11_code_only_in_its_own_repository_with_a_manifest_and_tests_keeps_both_ready(self):
        p = self.project({"requirements.txt": "requests==2.0\n", "tests/test_app.py": "def test_x():\n    pass\n",
                          "app.py": "x = 1\n"}, title="Service")
        rec = self.rec(p)
        self.assertTrue({"tests", "dependencies"} <= set(rec["ready"]), rec)
        q = self.project({"package.json": "{}\n", "web/index.js": "1\n"}, title="Web")
        rec = self.rec(q)
        self.assertIn("tests", rec["ready"], "a package.json's scripts are not read by name: it may have tests")
        self.assertIn("dependencies", [w["kind"] for w in rec["waiting"]], "no lockfile for npm audit to read")

    def test_FR_CHK1_AC_11_code_that_cannot_be_read_here_yet_waits_never_ready(self):
        p = self.project(None, title="Empty")
        rec = self.rec(p)
        why = {w["kind"]: w["why"] for w in rec["waiting"]}
        for kind in ("tests", "dependencies"):
            self.assertNotIn(kind, rec["ready"])
            self.assertIn("no working copy here yet", why[kind])


if __name__ == "__main__":
    unittest.main()
