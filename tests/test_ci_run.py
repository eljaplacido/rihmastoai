"""The Windows CI runner's quiet rerun of a few browser tests (tools/ci_run.py, FR-T1-AC-20).

On a small CI machine a browser wait can time out while two other test processes load it. A run whose only
failures are a few browser tests passes when those tests pass again ALONE; anything else still fails the run.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import ci_run  # noqa: E402

OUT = [
    "test_a (tests.test_ui_x.XTest.test_a) ... ok\n",
    "======================================================================\n",
    "FAIL: test_b (tests.test_ui_x.XTest.test_b)\n",
    "ERROR: setUpClass (tests.test_ui_y.YTest)\n",
    "FAIL: test_b (tests.test_ui_x.XTest.test_b)\n",
]


def fake_run(code: int, seen: list[list[str]]):
    def run(index, names, results, outs=None):
        seen.append(list(names))
        results[index] = code
    return run


class QuietRerunTest(unittest.TestCase):
    def test_FR_T1_AC_20_failed_tests_are_read_from_the_unittest_report_once_each(self):
        self.assertEqual(ci_run.failed_tests(OUT), ["tests.test_ui_x.XTest.test_b", "tests.test_ui_y.YTest"])

    def test_FR_T1_AC_20_a_few_browser_failures_that_pass_alone_pass_the_run(self):
        seen: list[list[str]] = []
        with mock.patch.object(ci_run, "run_one", fake_run(0, seen)):
            self.assertTrue(ci_run.quiet_rerun([0], {0: OUT}))
        self.assertEqual(seen, [["tests.test_ui_x.XTest.test_b", "tests.test_ui_y.YTest"]])

    def test_FR_T1_AC_20_a_browser_test_that_fails_alone_too_fails_the_run(self):
        with mock.patch.object(ci_run, "run_one", fake_run(1, [])):
            self.assertFalse(ci_run.quiet_rerun([0], {0: OUT}))

    def test_FR_T1_AC_20_a_failure_outside_the_browser_process_or_many_browser_failures_is_never_rerun(self):
        seen: list[list[str]] = []
        many = [f"FAIL: t{i} (tests.test_ui_x.XTest.t{i})\n" for i in range(ci_run.RERUN_MAX + 1)]
        with mock.patch.object(ci_run, "run_one", fake_run(0, seen)):
            self.assertFalse(ci_run.quiet_rerun([1], {1: OUT}))
            self.assertFalse(ci_run.quiet_rerun([0, 1], {0: OUT, 1: OUT}))
            self.assertFalse(ci_run.quiet_rerun([0], {0: many}))
            self.assertFalse(ci_run.quiet_rerun([0], {0: ["Traceback: the process crashed\n"]}))
        self.assertEqual(seen, [])

    def test_FR_T1_AC_20_main_passes_only_through_the_quiet_rerun(self):
        def shards(index, names, results, outs=None):
            results[index] = 1 if index == 0 else 0
            if outs is not None and index == 0:
                outs[0] = OUT
        with mock.patch.object(ci_run, "plan", return_value=[["tests.test_ui_x"], ["tests.test_other"]]), \
                mock.patch.object(ci_run, "run_one", side_effect=shards), \
                mock.patch.object(ci_run, "quiet_rerun", return_value=True) as rerun:
            self.assertEqual(ci_run.main(["--shards", "2"]), 0)
        rerun.assert_called_once()
        with mock.patch.object(ci_run, "plan", return_value=[["tests.test_ui_x"], ["tests.test_other"]]), \
                mock.patch.object(ci_run, "run_one", side_effect=shards), \
                mock.patch.object(ci_run, "quiet_rerun", return_value=False):
            self.assertEqual(ci_run.main(["--shards", "2"]), 1)


if __name__ == "__main__":
    unittest.main()
