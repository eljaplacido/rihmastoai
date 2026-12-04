"""Every test keeps its lanes, workspaces and console copies in its own temporary folder, never in ~/gf-lanes.

The kernel puts lanes and workspaces under ``$GF_LANES`` (kernel/lanes.py ``lanes_root``), and under ``~/gf-lanes``
when it is not set: a test that starts a cockpit or opens a console without it writes into the machine's real
lanes, where a person's own work lives, and leaves folders behind there.

- ``isolate(case, root=None)``: a patcher (already started, stopped at the case's cleanup) that points ``GF_LANES``
  at ``root`` or at ``case.tmp / "lanes"``;
- ``process_default()``: for a module that starts cockpits in-process (every browser test imports
  tests/test_ui_drive.py, which calls it): ``GF_LANES`` points at one temporary folder of this process, removed when
  it exits, unless the caller set it already. ``RIHMA_TEST_REAL_LANES=1`` turns both off, for a test run that means
  to use the real lanes.

tools/ci_run.py checks after a run that nothing new appeared under the real lanes (tools/ci_lanes_guard.py).
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

ENV = "GF_LANES"
REAL = "RIHMA_TEST_REAL_LANES"
_MADE: list[Path] = []


def real_wanted() -> bool:
    return os.environ.get(REAL) == "1"


def isolate(case: Any, root: Path | None = None) -> Any:
    """Point GF_LANES at the case's own folder for the case's life; None when the real lanes are wanted."""
    if real_wanted():
        return None
    where = Path(root) if root is not None else Path(case.tmp) / "lanes"
    patcher = mock.patch.dict(os.environ, {ENV: str(where)})
    patcher.start()
    case.addCleanup(patcher.stop)
    return patcher


def process_default() -> Path | None:
    """One temporary GF_LANES for this process, unless it is set already or the real lanes are wanted."""
    if real_wanted() or os.environ.get(ENV):
        return Path(os.environ[ENV]) if os.environ.get(ENV) else None
    made = Path(tempfile.mkdtemp(prefix="rihma-test-lanes-")).resolve() / "lanes"
    os.environ[ENV] = str(made)
    _MADE.append(made.parent)
    atexit.register(shutil.rmtree, made.parent, True)
    return made


__all__ = ["ENV", "REAL", "isolate", "process_default", "real_wanted"]
