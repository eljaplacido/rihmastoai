"""Run the test suite in a few parallel processes, streaming each one's output as it comes.

CI uses it on Windows, where starting processes is slow and the suite no longer fits one process in the job's time.
The browser tests (every module that drives Chrome, directly or through another test module) all run in ONE
process, one after another: two Chromes and two cockpits starting at once on a small CI machine time out at random
(the sign-in page never arrives), so they never run side by side. The other modules are shared out by file size
among the remaining processes. Each runs ``python -m unittest`` on its share from the repository root (the tests put
``tests/`` on their own path). Exit status is 0 only when every process passed, or when the only failures are a few
browser tests that then pass run again ALONE once everything else has finished (FR-T1-AC-20): on a small CI machine
a browser wait can time out while two other processes load it, and the log names each test that needed the quiet
rerun. A browser test that fails alone too, any failure outside the browser process, or more than RERUN_MAX browser
failures, fails the run.
Each process runs with its own temporary ``GF_LANES``, and the run fails when a new entry appears under the real
``~/gf-lanes/workspaces`` (or the caller's ``$GF_LANES/workspaces``) even if every test passed, naming it
(tools/ci_lanes_guard.py); ``RIHMA_TEST_REAL_LANES=1`` lets the processes use the real lanes.
Usage: ``python tools/ci_run.py --shards 2`` (one browser process and one other).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_lanes_guard  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
DRIVER = "test_ui_drive"
SHARDS_ENV = "RIHMA_SUITE_SHARDS"
SHARDS = [1]          # how many processes this run starts (main sets it)
RERUN_MAX = 5         # more browser failures than this is no load hiccup: the run fails without a rerun
FAILED = re.compile(r"^(?:FAIL|ERROR): \S+ \(([\w.]+)\)", re.M)
IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)


def modules() -> list[str]:
    """Every test module as a dotted name, the acceptance ones included."""
    found = sorted(TESTS.glob("test_*.py")) + sorted((TESTS / "acceptance").glob("test_*.py"))
    return [".".join(p.relative_to(ROOT).with_suffix("").parts) for p in found]


def _local_imports(path: Path) -> set[str]:
    """The modules of ``tests/`` that a file imports (by bare name, as the tests import each other)."""
    names = {(a or b).split(".")[-1] for a, b in IMPORT.findall(path.read_text(encoding="utf-8", errors="replace"))}
    return {n for n in names if (TESTS / f"{n}.py").is_file()}


def drives_browser(name: str, _seen: set[str] | None = None) -> bool:
    """Whether a test module drives Chrome: it imports the driver, or a test module that does."""
    seen = _seen if _seen is not None else set()
    path = ROOT / (name.replace(".", "/") + ".py")
    for dep in _local_imports(path):
        if dep == DRIVER:
            return True
        if dep not in seen:
            seen.add(dep)
            if drives_browser(f"tests.{dep}", seen):
                return True
    return False


def share(names: list[str], count: int) -> list[list[str]]:
    """The modules dealt out to ``count`` processes, the largest first, each to the lightest so far."""
    size = {n: (ROOT / (n.replace(".", "/") + ".py")).stat().st_size for n in names}
    out: list[list[str]] = [[] for _ in range(count)]
    load = [0] * count
    for name in sorted(names, key=lambda n: -size[n]):
        i = load.index(min(load))
        out[i].append(name)
        load[i] += size[name]
    return out


def run_one(index: int, names: list[str], results: dict[int, int], outs: dict[int, list[str]] | None = None) -> None:
    results[index] = 1          # failed until the process says otherwise: a crash here must never read as a pass
    # SHARDS_ENV tells a test that measures time that it shares the machine with the other processes.
    env = ci_lanes_guard.child_env(os.environ)     # its own temporary lanes, never ~/gf-lanes (CO-1)
    proc = subprocess.Popen([sys.executable, "-u", "-m", "unittest", "-v", *names], cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                            env={**env, SHARDS_ENV: str(SHARDS[0])})
    assert proc.stdout is not None
    for line in proc.stdout:
        print(f"[{index}] {line.rstrip()}", flush=True)
        if outs is not None:
            outs.setdefault(index, []).append(line)
    results[index] = proc.wait()
    ci_lanes_guard.drop(env)


def plan(shards: int) -> list[list[str]]:
    """The processes' shares: every browser module in the first, the rest dealt out among the others."""
    names = modules()
    browser = [n for n in names if n != f"tests.{DRIVER}" and drives_browser(n)] + [f"tests.{DRIVER}"]
    rest = [n for n in names if n not in browser]
    print(f"browser modules in one process: {len(browser)}; others: {len(rest)}", flush=True)
    return [p for p in [browser, *share(rest, max(1, shards - 1))] if p]


def failed_tests(lines: list[str]) -> list[str]:
    """The ids of the tests a unittest run reported FAIL or ERROR for, in order, once each."""
    return list(dict.fromkeys(FAILED.findall("".join(lines))))


def quiet_rerun(bad: list[int], outs: dict[int, list[str]]) -> bool:
    """Whether the only failures were a few browser tests (process 0) that pass when run again alone."""
    if bad != [0]:
        return False
    tests = failed_tests(outs.get(0, []))
    if not tests or len(tests) > RERUN_MAX:
        return False
    print(f"browser tests that failed while the machine was shared, run again alone: {', '.join(tests)}", flush=True)
    again: dict[int, int] = {}
    SHARDS[0] = 1
    run_one(9, tests, again)
    ok = again.get(9, 1) == 0
    print(f"quiet rerun: {'passed' if ok else 'FAILED again'}: {', '.join(tests)}", flush=True)
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shards", type=int, default=2)
    args = parser.parse_args(argv)
    # A test may print any character; the Windows console's code page can't encode them all, and a relay that
    # crashes on one would leave its process unread (and blocked on a full pipe). Replace what can't be shown.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    real = ci_lanes_guard.real_workspaces()
    before = ci_lanes_guard.snapshot(real)          # the real lanes as the run found them (CO-1)
    parts = plan(args.shards)
    SHARDS[0] = len(parts)
    results: dict[int, int] = {}
    outs: dict[int, list[str]] = {}
    threads = [threading.Thread(target=run_one, args=(i, p, results, outs)) for i, p in enumerate(parts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    bad = [i for i in range(len(parts)) if results.get(i, 1) != 0]      # a missing result is a failure
    print(f"shards: {len(parts)}; failed: {bad or 'none'}", flush=True)
    ok = not bad or quiet_rerun(bad, outs)
    leaks = ci_lanes_guard.leaked(before, ci_lanes_guard.snapshot(real))
    for line in ci_lanes_guard.said(leaks):
        print(line, flush=True)
    return 0 if ok and not leaks else 1


if __name__ == "__main__":
    raise SystemExit(main())
