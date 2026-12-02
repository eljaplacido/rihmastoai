"""The fixture of what runs where (FR-AUM1): a small home whose projects run things in every place Automations shows.

- **Loans**: an attached repository on GitHub (its folder's origin ``git@github.com:example/loans.git``) with two
  workflows (``ci.yml`` on push and pull request on GitHub's cloud runner; ``nightly.yml`` by hand on a self-hosted
  runner labelled ``build-box``, which the machine ``build-pc`` carries), a git hook (``pre-commit``), its secret
  scan passed, its tests failing three runs in a row for a real reason, and one automation (a change proposal when
  material is added) that ran once;
- **Rooms**: a project read from the machine ``build-server`` over ssh, where nothing runs, with no code of its own.

``world`` builds it and returns the projects and the automation's first run id.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from console_fakes import PERSON, attached, git_repo

from kernel import automations as au
from kernel import automations_run as arun
from kernel import machines
from kernel.checks import store as cstore

CI = """name: CI
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: python -m pytest
"""
NIGHTLY = """name: Nightly gates
on: workflow_dispatch
jobs:
  gates:
    runs-on: [self-hosted, windows, build-box]
    steps:
      - run: python tools/gates.py
"""
TESTS_FAILED = {"verdict": "failed", "summary": "python -m pytest: 2 failed, 5 passed",
                "evidence": ["FAILED tests/test_loans.py::test_due_date - AssertionError"]}
TESTS_SETUP = {"verdict": "failed", "summary": "python -m pytest: exit 2",
               "evidence": ["ERROR collecting tests/test_loans.py", "E   ModuleNotFoundError: No module named "
                            "'loans_core'", "Interrupted: 1 error during collection"]}
AUTOMATION = {"name": "Material added: look again", "trigger": {"kind": "event", "types": ["material_added"]},
              "action": {"kind": "change", "text": "{project} saw {event}: look again"}}


def checks(project: Any, tests: dict[str, Any] = TESTS_FAILED, runs: int = 3) -> None:
    """The secret scan passed once; the tests failed ``runs`` times in a row, each a day apart."""
    cstore.enable(project, "secrets", person=PERSON, persona="developer", every="1d")
    cstore.record(project, "secrets", cstore.enabled(project)["secrets"],
                  {"verdict": "passed", "summary": "no secret found in 12 files", "evidence": []},
                  person=PERSON, persona="developer", via="schedule")
    cstore.enable(project, "tests", person=PERSON, persona="developer", every="1d")
    for _ in range(runs):
        cstore.record(project, "tests", cstore.enabled(project)["tests"], dict(tests), person=PERSON,
                      persona="developer", via="schedule")
        project.factory.clock.advance(days=1)


def world(factory: Any, tmp: Path, *, tests: dict[str, Any] = TESTS_FAILED) -> dict[str, Any]:
    repo = git_repo(tmp / "loans", {"README.md": "# Loans\n", ".github/workflows/ci.yml": CI,
                                    ".github/workflows/nightly.yml": NIGHTLY,
                                    "tests/test_loans.py": "def test_due_date():\n    assert True\n"})
    subprocess.run(["git", "remote", "add", "origin", "git@github.com:example/loans.git"], cwd=repo, check=True,
                   capture_output=True)
    (repo / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
    loans = attached(factory, repo, "Loans")
    machines.add(factory, {"name": "build-pc", "reach": "hand", "labels": ["build-box"]}, person=PERSON,
                 persona="developer")
    machines.add(factory, {"name": "build-server", "reach": "ssh", "address": "build-server"}, person=PERSON,
                 persona="developer")
    rooms = factory.new_project("Rooms", mode="mixed", maturity="demo")
    rooms.write("adopted.json", {"origin": "build-server:tools/rooms"})
    checks(loans, tests)
    a = au.add(factory, dict(AUTOMATION, scope={"kind": "project", "projects": [loans.pid]}), person=PERSON,
               persona="developer")
    loans.log("material_added", {"name": "notes.md"})
    arun.tick(factory, arun.Tools())
    return {"loans": loans, "rooms": rooms, "repo": repo, "automation": a["id"], "run": f"{a['id']}-1"}


__all__ = ["AUTOMATION", "TESTS_FAILED", "TESTS_SETUP", "checks", "world"]
