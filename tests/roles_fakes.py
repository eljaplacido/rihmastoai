"""The demo's shipment webhook with its own epics, for the role views' tests (FR-ROL1): a copy of the demo home
(R-1..R-3 verified at the gate), the project's own scan (tests/epic_fakes.py) and a served cockpit to call."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from acc_fakes import WEBHOOK, copy_home, pid_of
from epic_fakes import own_scan
from test_acc_developer import Served

from kernel.store import Factory

PO = {"person": "Pia Product", "persona": "product_owner"}
BO = {"person": "Olli Owner", "persona": "business_owner"}
DEV = {"person": "Dev Tester", "persona": "developer"}


def demo(test: unittest.TestCase, prefix: str) -> tuple[Any, Any, Any]:
    """(factory, project, served) on a fresh copy of the demo home, removed when the test ends."""
    if shutil.which("git") is None:
        raise unittest.SkipTest("git is needed to build the demo home")
    tmp = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    test.addCleanup(shutil.rmtree, tmp, True)
    patcher = mock.patch.dict(os.environ, {"GF_LANES": str(tmp / "lanes")})
    patcher.start()
    test.addCleanup(patcher.stop)
    factory = Factory(copy_home(tmp))
    project = factory.project(pid_of(factory, WEBHOOK))
    own_scan(project)
    return factory, project, Served(test, factory)
