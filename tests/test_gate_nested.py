"""A suite run never starts Rihmasto's own suite again from inside itself (kernel/gate_own.py ``own_nested``).

A test that ran the suite of the repository it lives in would, inside that run, run it again, and again: dozens
of orphaned runners on the machine. The run marks its environment and a nested ask for Rihmasto's own suite is
refused; a product's suite (any other repository) still runs from inside one.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kernel import gate, gate_own
from kernel.store import REPO_ROOT


class NestedSuiteTest(unittest.TestCase):
    def test_own_suite_inside_a_suite_run_is_refused_without_running(self):
        with mock.patch.dict(os.environ, {gate_own.SUITE_MARK: "1"}), \
                mock.patch.object(subprocess, "run", side_effect=AssertionError("must not run")):
            got = gate.run_suite(REPO_ROOT)
        self.assertTrue(got["nested"])
        self.assertEqual(got["ran"], 0)
        self.assertIsNone(got["exit"])

    def test_own_nested_is_only_rihmastos_own_repository_inside_a_run(self):
        with tempfile.TemporaryDirectory() as product:
            with mock.patch.dict(os.environ, {gate_own.SUITE_MARK: "1"}):
                self.assertTrue(gate_own.own_nested(REPO_ROOT))
                self.assertFalse(gate_own.own_nested(Path(product)))
            env = {k: v for k, v in os.environ.items() if k != gate_own.SUITE_MARK}
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertFalse(gate_own.own_nested(REPO_ROOT))

    def test_a_suite_run_marks_its_environment(self):
        seen = {}

        def fake_run(argv, **kw):
            seen.update(kw["env"])
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as product:
            with mock.patch.object(gate.subprocess, "run", side_effect=fake_run):
                gate.run_suite(Path(product))
        self.assertEqual(seen.get(gate_own.SUITE_MARK), "1")


if __name__ == "__main__":
    unittest.main()
