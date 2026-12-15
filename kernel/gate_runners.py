"""Gate test runners: unittest (case-insensitive pattern), pytest, and non-Python brownfield suites."""

from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path
from typing import Any

# Inline unittest runner script executed in a subprocess inside isolation/standins.
_UNITTEST_RUNNER = r'''
import json, sys, unittest


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.seen = []

    def note(self, test, outcome):
        kind, scope = type(test).__name__, None
        if kind == "_FailedTest":
            scope = test._testMethodName
        elif kind == "_ErrorHolder":
            text = str(getattr(test, "description", ""))
            scope = text[text.find("(") + 1:text.rfind(")")] if "(" in text else text
        self.seen.append({"id": test.id(), "name": getattr(test, "_testMethodName", "") or "",
                          "outcome": outcome, "scope": scope})

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.note(test, "FAIL" if issubclass(err[0], test.failureException) else "ERROR")


def noting(name, outcome):
    def add(self, test, *rest):
        getattr(unittest.TextTestResult, name)(self, test, *rest)
        self.note(test, outcome)
    return add


for name, outcome in (("addSuccess", "ok"), ("addFailure", "FAIL"), ("addError", "ERROR"), ("addSkip", "skipped"),
                      ("addExpectedFailure", "expected failure"), ("addUnexpectedSuccess", "unexpected success")):
    setattr(Result, name, noting(name, outcome))
out, pattern = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
loader = unittest.TestLoader()
if pattern:
    p = pattern if "*" in pattern else "*%s*" % pattern
    ci = "".join("[%s%s]" % (c.lower(), c.upper()) if c.isalpha() else c for c in p)
    loader.testNamePatterns = [ci]
result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(loader.discover("tests"))
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"ran": result.testsRun, "seen": result.seen}, fh)
sys.exit(5 if result.testsRun == 0 and not result.skipped else 0 if result.wasSuccessful() else 1)
'''

# Inline pytest runner script executed in a subprocess so kernel/ never imports pytest directly.
_PYTEST_RUNNER = r'''
import json, sys, pytest


class Plugin:
    def __init__(self):
        self.seen = []
        self.ran = 0
        self.skipped_any = False

    def pytest_runtest_logreport(self, report):
        nodeid = report.nodeid
        raw = nodeid.rsplit("::", 1)[-1]
        name = raw.split("[", 1)[0]
        wasxfail = hasattr(report, "wasxfail")
        if report.when == "call":
            self.ran += 1
            if report.passed:
                outcome = "unexpected success" if wasxfail else "ok"
            elif report.skipped:
                outcome = "expected failure" if wasxfail else "skipped"
                self.skipped_any = self.skipped_any or not wasxfail
            else:
                outcome = "FAIL"
            self.seen.append({"id": nodeid, "name": name, "outcome": outcome, "scope": None})
        elif report.when == "setup" and report.skipped:
            outcome = "expected failure" if wasxfail else "skipped"
            self.skipped_any = self.skipped_any or not wasxfail
            self.seen.append({"id": nodeid, "name": name, "outcome": outcome, "scope": None})
        elif report.failed:
            self.ran += 1
            self.seen.append({"id": nodeid, "name": name, "outcome": "ERROR", "scope": nodeid})

    def pytest_collectreport(self, report):
        if report.failed:
            self.seen.append({"id": report.nodeid, "name": "", "outcome": "ERROR", "scope": report.nodeid})


out, pattern = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
plugin = Plugin()
args = ["-q", "-p", "no:cacheprovider"] + (["-k", pattern] if pattern else [])
code = pytest.main(args, plugins=[plugin])
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"ran": plugin.ran, "seen": plugin.seen}, fh)
if plugin.ran == 0 and not plugin.skipped_any and code == 5:
    sys.exit(5)
sys.exit(0 if code in (0, 5) and not any(r["outcome"] in ("FAIL", "ERROR") for r in plugin.seen) else 1)
'''

_JS_TEST_FILES = re.compile(r"\.(?:test|spec)\.(?:js|jsx|ts|tsx|mjs|cjs)$", re.IGNORECASE)
_JS_TEST_CALL = re.compile(r"""^\s*(?:it|test)\s*\(\s*['"]([^'"]+)['"]""", re.MULTILINE)
_PY_DEF_TEST = re.compile(r"^\s*def (test\w+)\s*\(", re.MULTILINE)
_PY_BARE_TEST = re.compile(r"^def (test\w+)\s*\(", re.MULTILINE)


def with_src_pythonpath(repo_dir: Path, env: dict[str, str]) -> dict[str, str]:
    """Prepend ``<repo_dir>/src`` to ``PYTHONPATH`` when a ``src/`` directory exists."""
    src_dir = Path(repo_dir) / "src"
    if not src_dir.is_dir():
        return dict(env)
    out = dict(env)
    prev = out.get("PYTHONPATH", "")
    out["PYTHONPATH"] = f"{src_dir}{os.pathsep}{prev}" if prev else str(src_dir)
    return out


def _has_bare_pytest_functions(repo_dir: Path) -> bool:
    tests_dir = Path(repo_dir) / "tests"
    if not tests_dir.is_dir():
        return False
    for path in sorted(tests_dir.rglob("test*.py"))[:100]:
        text = path.read_text(encoding="utf-8", errors="replace")
        if _PY_BARE_TEST.search(text) or re.search(r"^\s*(?:import pytest|from pytest\b)", text, re.MULTILINE):
            return True
    return False


def _declared_runner(repo_dir: Path) -> dict[str, Any] | None:
    cfg = Path(repo_dir) / ".rihmasto" / "test_runner.json"
    if not cfg.is_file():
        return None
    try:
        doc = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def select_python_runner(repo_dir: Path) -> str:
    """Return ``'pytest'`` when pytest is available and the repository uses pytest, else ``'unittest'``."""
    if importlib.util.find_spec("pytest") is None:
        return "unittest"
    repo = Path(repo_dir)
    declared = _declared_runner(repo)
    if declared and declared.get("runner") in ("pytest", "unittest"):
        return str(declared["runner"])
    if (repo / "pytest.ini").is_file() or any(repo.rglob("conftest.py")):
        return "pytest"
    for cfg, marker in (("pyproject.toml", "[tool.pytest"), ("setup.cfg", "[tool:pytest]"), ("tox.ini", "[pytest]")):
        p = repo / cfg
        if p.is_file() and marker in p.read_text(encoding="utf-8", errors="replace"):
            return "pytest"
    return "pytest" if _has_bare_pytest_functions(repo) else "unittest"


def runner_script(runner: str) -> str:
    """Return the inline test runner Python script for ``runner``."""
    return _PYTEST_RUNNER if runner == "pytest" else _UNITTEST_RUNNER


def _repo_files(repo_dir: Path) -> list[str]:
    out: list[str] = []
    skip = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = sorted(d for d in dirs if d not in skip and not d.startswith(".gnomon"))
        for f in sorted(files):
            rel = (Path(root) / f).relative_to(repo_dir).as_posix()
            out.append(rel)
    return out


def collect_all_test_names(repo_dir: Path) -> set[str]:
    """Collect Python and JS/TS test names in ``repo_dir``."""
    names: set[str] = set()
    repo = Path(repo_dir)
    tests_dir = repo / "tests"
    if tests_dir.is_dir():
        for path in tests_dir.rglob("test*.py"):
            names.update(_PY_DEF_TEST.findall(path.read_text(encoding="utf-8", errors="replace")))
    for rel in _repo_files(repo):
        if rel.endswith(".py") and (rel.startswith("test_") or rel.endswith("_test.py")):
            names.update(_PY_DEF_TEST.findall((repo / rel).read_text(encoding="utf-8", errors="replace")))
        elif _JS_TEST_FILES.search(rel):
            names.update(_JS_TEST_CALL.findall((repo / rel).read_text(encoding="utf-8", errors="replace")))
    return names


def _non_python_suite(repo_dir: Path) -> dict[str, Any] | None:
    declared = _declared_runner(repo_dir)
    if declared and isinstance(declared.get("command"), list) and declared["command"] \
            and declared.get("ecosystem") and declared.get("runner"):
        return {"ecosystem": str(declared["ecosystem"]), "runner": str(declared["runner"]),
                "tool": str(declared.get("tool") or declared["command"][0]),
                "command": [str(w) for w in declared["command"]]}
    from kernel.adopt import detect_tests

    files = _repo_files(repo_dir)
    for item in detect_tests(repo_dir, files):
        if item.get("ecosystem") != "python":
            return dict(item)
    return None


def _build_non_py_result(repo: Path, res: dict[str, Any], pattern: str | None) -> dict[str, Any]:
    code = res.get("exit")
    counts = res.get("counts") or {}
    ran = int(counts.get("passed") or 0) + int(counts.get("failed") or 0)
    if ran == 0 and code == 0:
        ran = 1
    names = sorted(collect_all_test_names(repo))
    if pattern:
        names = [n for n in names if pattern.casefold() in n.casefold()]
    outcome = "ok" if code == 0 else "FAIL"
    seen = [{"id": n, "name": n, "outcome": outcome, "scope": None} for n in names]
    return {"exit": code, "tests": {n: outcome for n in names}, "ran": ran, "seen": seen,
            "tail": res.get("tail") or []}


def run_non_python_suite(repo_dir: Path, *, pattern: str | None = None, timeout: int = 600) -> dict[str, Any] | None:
    """Execute a declared or detected non-Python test suite and adapt it to gate.run_suite format."""
    from kernel.adopt import run_baseline

    repo = Path(repo_dir)
    suite = _non_python_suite(repo)
    if suite is None:
        return None
    res = run_baseline(repo, suite, timeout=timeout)
    if res.get("verdict") == "not measured" and "exit" not in res:
        return None
    return _build_non_py_result(repo, res, pattern)
