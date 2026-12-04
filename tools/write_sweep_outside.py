"""The write sweep's places outside the home (tools/write_sweep.py, FR-SWP1): each beside the copy, never the user's.

The in-process cockpit writes a few places that are not in its home: the git working copies of a project's console
under the lanes root (kernel/lanes.py: GF_LANES, else ~/gf-lanes), stored keys (kernel/models_setup.py:
RIHMASTO_SECRETS_FILE, else ~/.rihmasto/secrets.json), and it reads the coding agents' sessions in the user's home
(kernel/agent_sessions.py: RIHMA_AGENTS_HOME). For the whole sweep each names a folder beside the copy, inside the
temporary folder, and is restored afterwards; the sweep refuses to start when that folder is not inside it.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

# the variable, and where it points under the folder beside the copy
PLACES = {"GF_LANES": "gf-lanes", "RIHMASTO_SECRETS_FILE": "rihmasto/secrets.json", "RIHMA_AGENTS_HOME": "user"}


def inside(path: Path, folder: Path) -> bool:
    """Whether ``path`` is ``folder`` or under it, both resolved."""
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def places(work: Path) -> dict[str, str]:
    """Where each place points for a sweep of the copy ``work``: beside it."""
    base = Path(work).parent / "outside"
    return {name: str(base / rel) for name, rel in PLACES.items()}


@contextlib.contextmanager
def beside(work: Path, refused: type[Exception]) -> Iterator[dict[str, str]]:
    """Point every place at a folder beside the copy for the sweep, then put the environment back as it was."""
    temp = Path(tempfile.gettempdir())
    named = places(work)
    for name, where in named.items():
        if not inside(Path(where), temp):
            raise refused(f"the sweep keeps {name} inside the temporary folder ({temp}), not at {where}")
    saved = {name: os.environ.get(name) for name in named}
    os.environ.update(named)
    try:
        yield named
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
