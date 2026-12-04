"""The test run's guard on the machine's real lanes (CO-1): a test run must leave ~/gf-lanes/workspaces as it found it.

The kernel keeps workspaces and console copies under ``$GF_LANES/workspaces``, or ``~/gf-lanes/workspaces`` when
``GF_LANES`` is not set (kernel/lanes.py). A test that forgets to set it writes into the real folder and leaves an
entry behind. tools/ci_run.py takes a ``snapshot`` of each real folder before the run and after it; ``leaked`` says
which entries are new, and ``said`` prints them, so the run fails with the folder named.

- ``real_workspaces(environ)``: ``~/gf-lanes/workspaces``, and ``$GF_LANES/workspaces`` when the caller set it;
- ``snapshot(dirs)``: each folder's entry names (empty when a folder is missing);
- ``child_env(environ)``: what each test process runs with: a fresh temporary ``GF_LANES``, unless
  ``RIHMA_TEST_REAL_LANES`` is set.

Reading only, except ``child_env``, which makes an empty temporary folder, and ``drop``, which removes it. It never
deletes or writes an entry of the real lanes.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

ENV = "GF_LANES"
REAL = "RIHMA_TEST_REAL_LANES"


def real_workspaces(environ: Mapping[str, str] | None = None) -> list[Path]:
    env = os.environ if environ is None else environ
    dirs = [Path.home() / "gf-lanes" / "workspaces"]
    if env.get(ENV):
        dirs.append(Path(env[ENV]) / "workspaces")
    return list(dict.fromkeys(dirs))


def snapshot(dirs: list[Path]) -> dict[Path, set[str]]:
    out: dict[Path, set[str]] = {}
    for d in dirs:
        try:
            out[d] = {p.name for p in d.iterdir()}
        except OSError:          # missing (or unreadable): nothing there to compare
            out[d] = set()
    return out


def leaked(before: dict[Path, set[str]], after: dict[Path, set[str]]) -> dict[Path, list[str]]:
    return {d: sorted(after.get(d, set()) - names) for d, names in before.items() if after.get(d, set()) - names}


def said(found: dict[Path, list[str]]) -> list[str]:
    return [f"test isolation: the run made {', '.join(names)} under {d}" for d, names in found.items()]


def child_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """A test process's lanes: its own temporary folder, unless the run means to use the real ones."""
    env = dict(os.environ if environ is None else environ)
    if not env.get(REAL, "").strip():
        env[ENV] = str(Path(tempfile.mkdtemp(prefix="rihma-ci-lanes-")) / "lanes")
    return env


def drop(env: Mapping[str, str]) -> None:
    """Remove the temporary lanes ``child_env`` made for a process that has ended (never any other folder)."""
    made = Path(env.get(ENV) or "").parent
    if made.name.startswith("rihma-ci-lanes-") and made.parent == Path(tempfile.gettempdir()):
        shutil.rmtree(made, ignore_errors=True)


__all__ = ["child_env", "drop", "leaked", "real_workspaces", "said", "snapshot"]
