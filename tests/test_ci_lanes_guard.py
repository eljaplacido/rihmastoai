"""Test isolation (FR-TIS1): every test keeps its lanes in its own temporary folder, and the suite's runner fails a run
that leaves a new entry under the machine's real ~/gf-lanes/workspaces, naming it, even when every test passed.

tools/ci_run.py's ``main`` is called with ``run_one`` stood in and the home pointed at a temporary folder: nothing
here starts a test process or reads the real home.
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import ci_lanes_guard  # noqa: E402
import ci_run  # noqa: E402
import lanes_isolation  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import lanes, workspace  # noqa: E402


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp(prefix="rihma-guard-home-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, True)
        for p in (mock.patch.object(Path, "home", return_value=self.home),
                  mock.patch.object(ci_run, "plan", return_value=[["tests.test_a"], ["tests.test_b"]]),
                  mock.patch.dict(os.environ, {}, clear=False)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("GF_LANES", None)
        os.environ.pop(ci_lanes_guard.REAL, None)
        self.envs: list[dict] = []

    def run_main(self, make: str | None = None) -> tuple[int, str]:
        real = self.home / "gf-lanes" / "workspaces"

        def run_one(index, names, results, outs=None):
            self.envs.append(ci_lanes_guard.child_env(os.environ))
            if make and index == 0:
                (real / make).mkdir(parents=True)
            results[index] = 0

        out = io.StringIO()
        with mock.patch.object(ci_run, "run_one", run_one), redirect_stdout(out):
            code = ci_run.main(["--shards", "2"])
        return code, out.getvalue()

    def test_FR_TIS1_AC_1_a_run_that_leaves_an_entry_in_the_real_workspaces_fails_naming_it(self) -> None:
        code, said = self.run_main(make="access-review-check-1")
        self.assertEqual(code, 1)
        self.assertIn("test isolation: the run made access-review-check-1 under", said)

    def test_FR_TIS1_AC_1_entries_there_before_the_run_and_a_missing_folder_pass(self) -> None:
        self.assertEqual(self.run_main()[0], 0)                                # no folder at all
        (self.home / "gf-lanes" / "workspaces" / "a-persons-own-work").mkdir(parents=True)
        self.assertEqual(self.run_main()[0], 0)                                # what was there stays, untouched
        self.assertTrue((self.home / "gf-lanes" / "workspaces" / "a-persons-own-work").is_dir())

    def test_FR_TIS1_AC_1_each_test_process_gets_its_own_temporary_lanes(self) -> None:
        self.run_main()
        lanes_dirs = {e["GF_LANES"] for e in self.envs}
        self.assertEqual(len(lanes_dirs), 2)
        for d in lanes_dirs:
            self.assertFalse(Path(d).is_relative_to(self.home), d)
            ci_lanes_guard.drop({"GF_LANES": d})                              # removed once the process ended
            self.assertFalse(Path(d).parent.exists())
        with mock.patch.dict(os.environ, {ci_lanes_guard.REAL: "1"}):
            self.assertNotIn("GF_LANES", ci_lanes_guard.child_env(os.environ))


class FactoryCaseTest(FactoryTestCase):
    def test_FR_TIS1_AC_2_a_factory_test_keeps_its_lanes_under_its_own_folder(self) -> None:
        self.assertTrue(lanes.lanes_root().is_relative_to(self.tmp))
        self.assertFalse(workspace.workspaces_root().is_relative_to(Path.home() / "gf-lanes"))

    def test_FR_TIS1_AC_2_a_process_default_never_overrides_lanes_already_set(self) -> None:
        before = os.environ["GF_LANES"]
        self.assertEqual(lanes_isolation.process_default(), Path(before))
        self.assertEqual(os.environ["GF_LANES"], before)


if __name__ == "__main__":
    unittest.main()
