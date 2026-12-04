"""This computer's recent branches of a working copy, read with work in progress's guarded git (FR-DEV3).

The same ``for-each-ref`` the probe runs on other machines (kernel/devprobe.py), through kernel/wip.py's ``_git``
(git_guard's flags, ``--no-optional-locks``, its timeout): the ten most recently committed branches with their last
commit and how far ahead of and behind what they track. Read only; ``None`` is "not measured", never no branches.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from kernel import wip

COUNT = 10
FORMAT = "--format=%(refname:short)%00%(committerdate:unix)%00%(upstream:track)"


def _row(line: str) -> dict[str, Any]:
    name, _, rest = line.partition("\0")
    when, _, track = rest.partition("\0")
    ahead = re.search(r"ahead (\d+)", track)
    behind = re.search(r"behind (\d+)", track)
    return {"name": name[:120], "last_commit_at": wip._iso(int(when)) if when.isdigit() else None,
            "ahead": int(ahead.group(1)) if ahead else 0, "behind": int(behind.group(1)) if behind else 0}


def branches(folder: str | Path) -> list[dict[str, Any]] | None:
    """The working copy's newest branches, or None when they could not be read."""
    repo = Path(folder)
    if not (repo / ".git").exists():
        return None
    try:
        got = wip._git(repo, "for-each-ref", f"--count={COUNT}", "--sort=-committerdate", FORMAT, "refs/heads")
    except (OSError, subprocess.SubprocessError):
        return None
    if got.returncode != 0:
        return None
    return [_row(line) for line in got.stdout.decode("utf-8", "replace").splitlines() if line.strip()]


__all__ = ["branches"]
