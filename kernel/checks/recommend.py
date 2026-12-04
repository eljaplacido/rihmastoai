"""The checks a solution type starts from (FR-CHK1): what Health suggests first for the project's profile, the way
automations are suggested (kernel/automation_suggest.py). A suggestion is offered, never enabled on its own: the
person enables each one, signed, as any check.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

# By profile (kernel/profiles.py): the kinds of check that type needs first, most useful first.
BY_PROFILE: dict[str, tuple[str, ...]] = {
    "web_service": ("tests", "probe", "ci", "dependencies", "secrets", "destinations"),
    "integration": ("tests", "probe", "destinations", "ci", "secrets", "dependencies"),
    "mobile_prototype": ("tests", "ci", "dependencies", "licences"),
    "ml_pipeline": ("tests", "executions", "dependencies", "licences", "secrets"),
    "agentic_workflow": ("tests", "secrets", "security_gate", "dependencies", "ci"),
    "harness_engineering": ("tests", "ci", "secrets", "security_gate"),
    "ops_agent": ("tests", "secrets", "security_gate", "ci"),
    "automation": ("tests", "executions", "secrets", "ci"),
    # the shapes of real projects (kernel/profiles_shapes.py, FR-HLT2): a game targets the licences of its engine
    # and asset packages; knowledge and tooling (documents first) only what could leak
    "game": ("tests", "ci", "dependencies", "licences", "secrets"),
    "library_cli": ("tests", "ci", "dependencies", "licences"),
    "ml_experiment": ("tests", "dependencies", "licences", "secrets"),
    "data_pipeline": ("tests", "executions", "dependencies", "secrets"),
    "knowledge_tooling": ("secrets",),
}
DEFAULT = ("tests", "ci", "dependencies", "secrets")
# The kinds that read where the project runs, not its code: the only ones a project with no code yet can measure.
NO_CODE = ("probe", "destinations", "executions")
# Whether a code folder has tests, by (folder, when git's index last changed): opening one project asked it three
# times (Health, its state, its next step), each listing the files with git and reading its test configs. Kept for
# FOUND_FOR seconds, so an edit git has not taken yet is still seen soon.
FOUND_FOR = 10.0
_FOUND: dict[tuple[str, int], tuple[float, bool]] = {}
NEEDS_WORDS = {"url":"the address it should call", "command": "the command it runs", "report": "the report it reads"}


def _waits(check: Any, coded: bool) -> str | None:
    """Why a suggested kind cannot be enabled as it is (no code yet, or a setting only a person can give), or None."""
    if not coded and check.kind not in NO_CODE:
        return "the project has no code yet: attach its code first"
    if check.needs:
        return "needs " + ", ".join(NEEDS_WORDS.get(n, n) for n in check.needs) + ": set it in Enable a check"
    return None


def _code_root(project: Any) -> Path | None:
    """The folder of the project's code as it is now (read only: nothing is cloned), or None when there is none."""
    from kernel.console import workspace

    ws = workspace(project)
    path = Path(ws["path"]) if ws.get("path") else None
    return path if path is not None and path.is_dir() and ws.get("exists") else None


def _no_tests(project: Any, root: Path) -> bool:
    """No test command stated and none found by rule: the tests check's own rule (kernel/checks/suite.py)."""
    from kernel import adopt
    from kernel.attach import git
    from kernel.runner_record import chosen

    if chosen(project, runs="here"):
        return False
    index = root / ".git" / "index"
    key = (str(root), index.stat().st_mtime_ns if index.is_file() else 0)
    now = time.monotonic()
    kept = _FOUND.get(key)
    if kept is not None and now - kept[0] < FOUND_FOR:
        return not kept[1]
    files = [f for f in git(root, "ls-files", "-z", check=False).split("\0") if f]
    found = bool(adopt.detect_tests(root, files))
    if len(_FOUND) > 256:
        _FOUND.clear()
    _FOUND[key] = (now, found)
    return not found


NO_PACKAGES = "no list of the packages it uses (a lockfile or manifest) is in its code: add one first"
NO_TESTS = "no test command was found in its code: map its own test runner first"
NOT_HERE = ("its code has no working copy here yet: Health says what it can measure after the first run or once the "
            "console opens it")
# By name alone, files that may give the test suite something to run (kernel/adopt.py detect_tests): a test file,
# a test configuration, or a build file whose own runner finds the tests; a package.json's scripts are not read.
TEST_NAMES = re.compile(r"(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.(?:py|go)|conftest\.py|pytest\.ini|tox\.ini|"
                        r"package\.json|Cargo\.toml|pom\.xml|build\.gradle(?:\.kts)?)$")
_TREE: dict[tuple[str, int], tuple[float, list[str] | None]] = {}


def _head_stamp(git_dir: Path) -> int:
    """When the repository's HEAD last moved: its branch's ref file, else packed-refs, else HEAD itself."""
    head = git_dir / "HEAD"
    text = head.read_text(encoding="utf-8", errors="replace").strip() if head.is_file() else ""
    ref = git_dir / text[5:].strip() if text.startswith("ref: ") else head
    for path in (ref, git_dir / "packed-refs", head):
        if path.is_file():
            return path.stat().st_mtime_ns
    return 0


def _tree(project: Any) -> list[str] | None:
    """The file paths of the project's own repository (repo.git) at HEAD, read without cloning; None when it cannot
    be read. Kept by when HEAD last moved, for FOUND_FOR seconds."""
    from kernel.attach import _GIT_ENV, _GIT_SAFE

    git_dir = project.path("repo.git")
    try:
        key = (str(git_dir), _head_stamp(git_dir))
        now = time.monotonic()
        kept = _TREE.get(key)
        if kept is not None and now - kept[0] < FOUND_FOR:
            return kept[1]
        argv = ["git", *_GIT_SAFE, "--git-dir", str(git_dir), "ls-tree", "-r", "-z", "--name-only", "HEAD"]
        out = subprocess.run(argv, capture_output=True, timeout=20, env=dict(os.environ) | _GIT_ENV)  # no prompt
        names = [n for n in out.stdout.decode("utf-8", "replace").split("\0") if n] if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if len(_TREE) > 256:
        _TREE.clear()
    _TREE[key] = (now, names or None)
    return names or None


def _by_names(project: Any, kind: str) -> str | None:
    """Why a kind cannot measure code that has no working copy here, read by name from its own repository; when even
    that cannot be read, it waits for the working copy, never offered as ready."""
    from kernel.checks.deps import lists_packages
    from kernel.runner_record import chosen

    names = _tree(project)
    if names is None:
        return NOT_HERE
    if kind == "dependencies":
        return None if lists_packages(names) else NO_PACKAGES
    if chosen(project, runs="here") or any(TEST_NAMES.search(n) for n in names):
        return None
    return NO_TESTS


def _cannot_measure(project: Any, kind: str, root: Path | None) -> str | None:
    """Why a kind could never measure this project's code as it is, by the rule its own check uses (SW-health-7):
    no list of packages for the dependency audit, no test command for the test suite. None when it can. Code with
    no working copy here yet is read by name from the project's own repository (nothing is cloned)."""
    if kind not in ("dependencies", "tests"):
        return None
    if root is None:
        return _by_names(project, kind) if project.path("repo.git").is_dir() else None
    try:
        if kind == "dependencies":
            from kernel.checks.deps import packages

            if packages(root) or any(root.glob("*.lock")):
                return None
            return NO_PACKAGES
        found = not _no_tests(project, root)
        return None if found else NO_TESTS
    except (OSError, RuntimeError, ValueError):
        return None


def _waiting(project: Any, cat: dict[str, Any], missing: list[str], coded: bool) -> dict[str, str]:
    """Each kind not enabled that cannot be as it is, with why: no code yet, a setting only a person gives, or
    nothing in its code it could measure."""
    root = _code_root(project) if coded and missing else None
    out = {}
    for k in missing:
        why = _waits(cat[k], coded) or _cannot_measure(project, k, root)
        if why:
            out[k] = why
    return out


def for_project(project: Any, enabled: Any = ()) -> dict[str, Any]:
    """The kinds suggested for the project's type, which of them are not enabled yet, and the type in words. Of
    those not enabled, ``ready`` can be enabled as they are; ``waiting`` says why each other one cannot yet."""
    from kernel.checks import catalogue
    from kernel.health_causes import has_code
    from kernel.profiles import PROFILES

    profile = str(project.meta.get("profile") or "")
    cat = catalogue()
    kinds = [k for k in BY_PROFILE.get(profile, DEFAULT) if k in cat]
    on = {str(k).split(":")[0] for k in enabled}
    label = (PROFILES.get(profile) or {}).get("label") or "this kind of project"
    missing = [k for k in kinds if k not in on]
    waiting = _waiting(project, cat, missing, has_code(project))
    return {"profile": profile or None, "label": label, "kinds": kinds, "missing": missing,
            "ready": [k for k in missing if k not in waiting],
            "waiting": [{"kind": k, "label": cat[k].label, "why": why} for k, why in waiting.items()]}
