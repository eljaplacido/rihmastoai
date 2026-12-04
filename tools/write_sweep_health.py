"""The write sweep's resolvers for Health's acts (tools/write_sweep.py, FR-SWP1, FR-HLT2): a path left out of the secret
scan and read again, a folder left out of it, the CI check's repository and checks run again as one job. Each reads
the record its operation acts on the way Explain reads it, and returns the project and the arguments; with none it
raises NotPressed("nothing").

Naming the CI check's repository runs the check once after, which reads GitHub: it is not pressed ("outside"). The
batch runs the main project's secret scan (enabled first in the sweep's order, by enable_check) and is waited for, so
its record is there when the sweep reads it back.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_areas import _main  # the home's main project, or not pressed
from write_sweep_args import NotPressed

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


def _secrets_on(p: Any) -> None:
    from kernel.checks import store as cstore

    if "secrets" not in cstore.enabled(p):
        raise NotPressed("nothing", "the secret scan enabled on a project")


def exclude_path(f: Any) -> Found:
    p = _main(f)
    return p, {"path": "tests/fixtures", "why": REASON}


def excluded_path(f: Any) -> Found:
    """A path a person left out of the secret scan, read again."""
    from kernel.checks import secret_exclude

    p = _main(f)
    rows = [r for r in secret_exclude.listed(p, "secrets") if r.get("state") == "active"]
    if not rows:
        raise NotPressed("nothing", "a path left out of the secret scan")
    return p, {"path": rows[0]["path"], "why": REASON}


def exclude_folder(f: Any) -> Found:
    p = _main(f)
    _secrets_on(p)
    return p, {"check": "secrets", "folder": "vendor", "reason": REASON}


def ci_repo(f: Any) -> Found:
    raise NotPressed("outside", "the CI check runs once after, reading GitHub")


def run_batch(f: Any) -> Found:
    p = _main(f)
    _secrets_on(p)
    return None, {"pairs": [[p.pid, "secrets"]], "wait": True}


HEALTH: dict[str, Callable[[Any], Found]] = {
    "exclude_secret_path": exclude_path, "revoke_secret_exclusion": excluded_path,
    "exclude_check_folder": exclude_folder, "set_ci_repo": ci_repo, "run_checks": run_batch,
}

__all__ = ["HEALTH"]
