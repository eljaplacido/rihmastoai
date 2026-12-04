"""The project's own test suite, and a command of your own whose exit code decides (FR-CHK1).

What the tests check runs: its own ``command`` setting; else the project's test-runner record when a person said
it runs here (the console's stated test command, the test roots mapped in its own sources, or a runner mapped to
run here; kernel/runner_record.py, FR-TRN1), each root's command in its own folder of the workspace; else the
commands found by rule, each in the test root it was found for.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result
from kernel.checks.tools import run_tool


def _stated(ctx: Ctx) -> list[tuple[str, str]]:
    """Each (folder, command) a person said the tests run with here; [] when nobody said one."""
    line = str(ctx.config.get("command") or "").strip()
    if line:
        return [("", line)]
    from kernel.runner_record import chosen

    got = chosen(ctx.project, runs="here")
    return [(r["cwd"], r["command"]) for r in got["roots"]] if got else []


def _by_line(ctx: Ctx, line: str, what: str, cwd: str = "") -> dict[str, Any]:
    from kernel.console import split
    from kernel.console_offers import needs_shell

    shell = needs_shell(line) or ctx.config.get("shell") is True
    argv = [line] if shell else split(line)
    if not argv:
        return not_measured(f"the {what} is empty")
    timeout = int(ctx.config.get("timeout") or ctx.timeout)
    ran = run_tool(ctx, argv, timeout=timeout, shell=shell, cwd=cwd)
    said = f"{line} (in {cwd})" if cwd else line
    if ran.code is None:
        return not_measured(ran.why, [f"$ {said}"])
    if _none_ran(line, ran):
        return not_measured(f"{said}: no test ran (exit {ran.code})", [f"$ {said}", *ran.tail()],
                            cause="tests_none_ran")
    counts = _counts(ran.out)
    if ran.code != 0 and _never_ran(ran.out, counts):
        return _collection(ctx, said, ran, cwd)
    verdict = "passed" if ran.code == 0 else "failed"
    return result(verdict, f"{said}: exit {ran.code}", [f"$ {said}", *ran.tail()], exit=ran.code, cwd=cwd,
                  counts=counts, **({"cause": "tests_failing"} if verdict == "failed" else {}))


# Python before 3.12 exits 0 when unittest found no test; a run of nothing is never a pass
_NONE_RAN = re.compile(r"^Ran 0 tests\b|^collected 0 items\b|\bno tests ran\b", re.M)
_COUNT = re.compile(r"(\d+) (passed|failed|errors?|skipped)\b")


def _none_ran(line: str, ran: Any) -> bool:
    """Whether the run ran no test: pytest's or unittest's exit 5, or an exit 0 whose output says nothing ran."""
    if ran.code == 5:
        return any(w in line for w in ("pytest", "unittest"))
    return ran.code == 0 and bool(_NONE_RAN.search(ran.out))
_MISSING = re.compile(r"No module named ['\"]([A-Za-z0-9_.]+)['\"]")


def _counts(out: str) -> dict[str, int]:
    """pytest's last summary line as numbers: passed, failed, errors, skipped (what it said, nothing guessed)."""
    got: dict[str, int] = {}
    for line in reversed(out.strip().splitlines()[-5:]):
        for n, word in _COUNT.findall(line):
            got.setdefault("errors" if word.startswith("error") else word, int(n))
        if got:
            break
    return got


def _never_ran(out: str, counts: dict[str, int]) -> bool:
    """Errors while collecting and no test passed or failed: no test ran (kernel/assess_precise.py never_ran)."""
    return "during collection" in out and not counts.get("passed") and not counts.get("failed")


def _collection(ctx: Ctx, said: str, ran: Any, cwd: str) -> dict[str, Any]:
    """Not measured, with why: a package of the project's own that the tests cannot import from where they were
    started (tests_wrong_folder: run them in that package's folder, as its own CI does), or a package that is not
    installed here (tests_missing_deps)."""
    missing = sorted(set(_MISSING.findall(ran.out)))
    lines = [f"$ {said}", *[ln for ln in ran.out.splitlines() if "No module named" in ln][:3], *ran.tail(4)]
    root, _ = ctx.workspace()
    own = [m for m in missing if _inside(Path(root) / cwd, m.split(".")[0])]
    if own:
        return not_measured(f"{said}: no test ran: the tests cannot import the project's own package {own[0]} from "
                            "where they were started; run them in its folder, as the project's own CI does",
                            lines, cause="tests_wrong_folder", module=own[0], cwd=cwd)
    what = f"package {missing[0]} is not installed here" if missing else "the tests could not be collected here"
    return not_measured(f"{said}: no test ran: {what}", lines, cause="tests_missing_deps",
                        **({"module": missing[0]} if missing else {}), cwd=cwd)


def _inside(top: Path, name: str, depth: int = 3) -> bool:
    """Whether a folder or module ``name`` of the project's own sits below ``top`` (not at its top: from there it
    would import), up to ``depth`` folders down, skipping virtual environments and node_modules."""
    skip = {".git", ".venv", "venv", "node_modules", "site-packages", "__pycache__", "dist", "build"}
    level = [p for p in top.iterdir() if p.is_dir() and p.name not in skip] if top.is_dir() else []
    for _ in range(depth):
        nxt: list[Path] = []
        for folder in level:
            if (folder / name).is_dir() or (folder / f"{name}.py").is_file():
                return True
            try:
                nxt.extend(p for p in folder.iterdir() if p.is_dir() and p.name not in skip)
            except OSError:
                continue
        level = nxt[:400]
    return False


def _each(ctx: Ctx, lines: list[tuple[str, str]]) -> dict[str, Any]:
    """Every (folder, command) run in turn, as one result: failed if one failed, passed if all passed."""
    from kernel.verdicts import combine_verdicts

    runs = [_by_line(ctx, line, "test command", cwd) for cwd, line in lines]
    verdict = combine_verdicts([r["verdict"] for r in runs])
    evidence = [e for r in runs for e in r["evidence"]]
    summary = "; ".join(r["summary"] for r in runs)
    verdict = verdict if verdict in ("passed", "failed") else "not measured"
    # each root's own folder and counts, and the cause of the first root that set the verdict (FR-HLT1)
    cause = next((r["cause"] for r in runs if r["verdict"] == verdict and r.get("cause")), None)
    roots = [{"cwd": cwd, "verdict": r["verdict"], "counts": r.get("counts") or {}}
             for (cwd, _), r in zip(lines, runs, strict=False)]
    return result(verdict, summary, evidence, roots=roots, **({"cause": cause} if cause else {}))


def _detected(ctx: Ctx) -> dict[str, Any]:
    from kernel import adopt
    from kernel.attach import git

    root, _ = ctx.workspace()
    files = [f for f in git(root, "ls-files", "-z", check=False).split("\0") if f]
    tests = adopt.detect_tests(Path(root), files)
    if not tests:
        return not_measured("no test command was found by rule and none is stated (state one in the console's "
                            "settings, or give this check a command)")
    return _each(ctx, [(str(t.get("cwd") or ""), " ".join(t["command"])) for t in tests])


def tests(ctx: Ctx) -> dict[str, Any]:
    from kernel.checks import imported_tests as imported  # results produced on another machine (FR-HLT2)

    lines = [] if ctx.config.get("source") == imported.SOURCE else _stated(ctx)
    if ctx.config.get("source") == imported.SOURCE or (not lines and imported.elsewhere(ctx.project)):
        return imported.as_result(ctx.project, imported.latest(ctx.project))
    if not lines:
        if (latest := imported.latest(ctx.project)) is not None:
            return imported.as_result(ctx.project, latest)
        return _detected(ctx)
    if len(lines) == 1 and not lines[0][0]:
        return _by_line(ctx, lines[0][1], "test command")
    return _each(ctx, lines)


def custom(ctx: Ctx) -> dict[str, Any]:
    line = str(ctx.config.get("command") or "").strip()
    if not line:
        return not_measured("a custom check needs a command (its exit code decides)")
    return _by_line(ctx, line, "command")


CHECKS = (
    Check("tests", "Test suite", "the project's own test suite: the stated test command, else the one found by rule",
          tests, options=("command", "timeout", "shell", "source"), runs_code=True, every="1d"),
    Check("custom", "Custom check", "a command of your own, run in the workspace: exit 0 passes, any other fails",
          custom, options=("command", "timeout", "shell"), needs=("command",), runs_code=True),
)
