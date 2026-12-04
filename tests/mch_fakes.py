"""Fixtures for projects that live on several machines (FR-MCH1, FR-MCH2): a "machine" is a folder of the test.

tests/fake_ssh.py stands in for the person's ssh (``RIHMA_SSH_PROGRAM``), for Rihmasto's own reads and for git's fetch
alike: a machine reached as ``dana@laptop`` is the folder ``<root>/laptop``, its ``C:/work/game`` is
``<root>/laptop/C/work/game`` and its ``~/src/app`` is ``<root>/laptop/home/src/app``; the host ``sleepy`` is a
machine that is off (it times out). Nothing leaves this computer; every name is invented.

Also the build area's rows for the exhaustive inventories (C17): ``write_rows`` (tests/test_brief_ln.py) and
``cli_writes`` (tests/test_access.py).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest import mock

FAKE = [sys.executable, str(Path(__file__).parent / "fake_ssh.py")]
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
WHO = {"person": "Dana Example", "persona": "developer"}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, name: str, text: str, message: str | None = None) -> str:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message or f"add {name}")
    return git(repo, "rev-parse", "HEAD")


def there(root: Path, host: str, path: str) -> Path:
    """The test folder that plays ``path`` on machine ``host`` (as tests/fake_ssh.py maps it)."""
    p = path.replace("\\", "/")
    if p.startswith("~/"):
        p = "home/" + p[2:]
    elif len(p) > 2 and p[1] == ":":
        p = p[0] + p[2:]
    return root / host / p.lstrip("/")


def machine_repo(root: Path, host: str, path: str, *, branch: str = "main") -> Path:
    """A git working copy on the "machine": a README and a source file committed, then work left uncommitted."""
    repo = there(root, host, path)
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", branch)
    commit(repo, "README.md", "# Game\n\nA small game.\n", "first")
    commit(repo, "src/game.py", "def score():\n    return 1\n", "the game")
    return repo


def uncommitted(repo: Path, modified: int = 2, untracked: int = 1) -> None:
    for i in range(modified):
        (repo / "src" / "game.py").write_text(f"def score():\n    return {i + 2}\n", encoding="utf-8")
        (repo / "README.md").write_text(f"# Game {i}\n", encoding="utf-8")
    for i in range(untracked):
        (repo / "assets").mkdir(exist_ok=True)
        (repo / "assets" / f"secret-level-{i}.txt").write_text("level\n", encoding="utf-8")


def fake_ssh(case: Any, root: Path) -> None:
    """Every ssh of this test is tests/fake_ssh.py with ``root`` holding the machines."""
    patcher = mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(FAKE), "FAKE_SSH_ROOT": str(root)})
    patcher.start()
    case.addCleanup(patcher.stop)


def register(factory: Any, name: str, address: str, *, os_: str = "linux", reach: str = "ssh",
             agents: list[str] | None = None) -> dict[str, Any]:
    from kernel import machines

    fields = {"name": name, "reach": reach, "address": address, "os": os_}
    if agents:
        fields["agents"] = agents
    return machines.add(factory, fields, person="Ilkka Example", persona="it")


def adopt_from(factory: Any, title: str, source: str, **kw: Any) -> Any:
    from kernel.adopt import adopt

    with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
        return adopt(factory, title, source=source, intent="maintain", **(WHO | kw))


def adopt_local(factory: Any, title: str, folder: Path) -> Any:
    return adopt_from(factory, title, str(folder))


def tree(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` with its bytes (the .git folder too): nothing may be written there."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# -- the exhaustive inventories (C17) -----------------------------------------------------------------------------

TITLE = "Orders on a box"


def _world(case: Any) -> Any:
    """An adopted project whose official copy is on a machine that is off, the machine registered, ssh faked."""
    from kernel import machine_copy

    found = [p for p in case.factory.projects() if p.meta.get("title") == TITLE]
    if found:
        return found[0]
    root = case.tmp / "mch-machines"
    folder = case.tmp / "mch-orders"
    if not (folder / ".git").exists():
        folder.mkdir(parents=True, exist_ok=True)
        git(folder, "init", "-q", "-b", "main")
        commit(folder, "README.md", "# Orders\n")
    fake_ssh(case, root)
    register(case.factory, "sleepy-box", "sleepy")
    project = adopt_local(case.factory, TITLE, folder)
    machine_copy.record_adopted(project, "sleepy-box:/srv/orders", **WHO)
    return project


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The area's signed writes: Read now, a check of a folder on a machine, the official copy moved back here."""
    project = _world(case)
    pid, folder = project.pid, (case.tmp / "mch-orders").as_posix()
    return [("post_copy_read", "POST", f"/api/projects/{pid}/copy/read",
             lambda who, got: {"person": who, "persona": "business_owner"}),
            ("post_machine_probe", "POST", "/api/machines/sleepy-box/probe",
             lambda who, got: {"path": "/srv/orders", "person": who, "persona": "developer"}),
            ("post_copy_set", "POST", f"/api/projects/{pid}/copy",
             lambda who, got: {"machine": "this", "path": folder, "why": "the work moved back", "person": who,
                               "persona": "developer"})]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """The area's signed commands, for a persona the local user is not granted where they act."""
    who = ["--person", "Mallory Example"]
    return {"official-copy read": ["official-copy", "read", pid, *who, "--persona", "developer"],
            "official-copy set": ["official-copy", "set", pid, "--machine", "this", "--path", str(tmp), *who,
                                  "--persona", "developer"]}


__all__ = ["FAKE", "WHO", "adopt_from", "adopt_local", "cli_writes", "commit", "fake_ssh", "git", "machine_repo",
           "register", "there", "tree", "uncommitted", "write_rows"]
