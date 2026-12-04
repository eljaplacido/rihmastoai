"""The results report for one revision (FR-RES1): what was run on it and what it showed, from the real outputs.

    python tools/results_report.py build --run RUN_DIR                  # reads RUN_DIR, writes docs/results/
    python tools/results_report.py build --run RUN_DIR --run-contract   # runs the two contract tools first
    python tools/results_report.py build --run RUN_DIR --shots docs/screenshots/<short sha> --rev <sha>

It gathers, for one revision:

- the unittest summary (counts, failures, skips) from ``suite.txt`` (the output of ``python tools/ci_run.py`` or
  ``python -m unittest``) or ``suite.json`` ({"ran", "failures", "errors", "skipped", "failed"});
- the contract check and the trace (``contract_check.txt``, ``contract_trace.json``; ``--run-contract`` makes them);
- the quality gate (``gate.txt``, the output of ``python tools/quality.py --gate``);
- the acceptance matrix's cells and their states (docs/acceptance.md) and its tests (tests/acceptance/);
- every browser test module (those that drive Chrome, as tools/ci_run.py finds them), each passed, failed, skipped
  or not run, from ``browser.txt`` (``python -m unittest -v`` over them);
- the screenshot index: each PNG named ``<view>--<persona>--<theme>--<width>.png`` (tests/test_ui_tour_shots.py).

What has no output in RUN_DIR is said as "not run": never "passed", never 0. It writes
``docs/results/<date>-<short sha>.md`` and a self-contained HTML twin, and points docs/results/README.md's
"Latest:" line at it. Paths in the report are relative to the repository; nothing else of the machine is written.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
NOT_RUN = "not run"
DRIVER = "test_ui_drive"
IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)
RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
COUNTS = re.compile(r"(failures|errors|skipped|expected failures|unexpected successes)=(\d+)")
FAILED = re.compile(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", re.M)
VERBOSE = re.compile(r"^(\w+) \(([\w.]+)\)(?:\n[^\n]*?)? \.\.\. (ok|FAIL|ERROR|skipped|expected failure)", re.M)
SHOT = re.compile(r"^(?P<view>[\w-]+)--(?P<persona>[\w-]+)--(?P<theme>light|dark)--(?P<width>\d+)\.png$")
CELL = re.compile(r"^\| `(?P<cell>[^`]+)` \|.*\| (?P<state>[^|]+?) \|\s*$", re.M)


def _text(path: Path) -> str | None:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None


# -- the suite ------------------------------------------------------------------------------------------------------

def suite(run: Path) -> dict[str, Any]:
    """The unittest summary of the whole run, or not run."""
    given = _text(run / "suite.json")
    if given is not None:
        data = json.loads(given)
        out = {k: int(data.get(k) or 0) for k in ("ran", "failures", "errors", "skipped")}
        out["failed"] = list(data.get("failed") or [])
        out["state"] = "passed" if not (out["failures"] or out["errors"]) and out["ran"] else "failed"
        return out
    text = _text(run / "suite.txt")
    if text is None or not RAN.search(text):
        return {"state": NOT_RUN}
    return summary(text)


def summary(text: str) -> dict[str, Any]:
    """Counts from unittest output; several processes' summaries (tools/ci_run.py) are added up."""
    out = {"ran": sum(int(n) for n in RAN.findall(text)), "failures": 0, "errors": 0, "skipped": 0}
    for line in re.findall(r"^(?:OK|FAILED) \(([^)]*)\)\s*$", text, re.M):
        for key, n in COUNTS.findall(line):
            if key in out:
                out[key] += int(n)
    out["failed"] = sorted({f"{where}" for _, where in FAILED.findall(text)})
    clean = not (out["failures"] or out["errors"]) and "FAILED" not in re.findall(r"^(OK|FAILED)\b", text, re.M)
    out["state"] = "passed" if clean and out["ran"] else "failed"
    return out


# -- the contract, the gate and the acceptance matrix ---------------------------------------------------------------

def contract(run: Path) -> dict[str, Any]:
    check, trace = _text(run / "contract_check.txt"), _text(run / "contract_trace.json")
    out: dict[str, Any] = {"check": {"state": NOT_RUN}, "trace": {"state": NOT_RUN}}
    if check is not None:
        verdict = re.search(r"^(PASSED|FAILED)\b(.*)$", check, re.M)
        out["check"] = ({"state": verdict.group(1).lower(), "said": verdict.group(0).strip()} if verdict else
                        {"state": "failed", "said": "no verdict in its output"})
    if trace is not None:
        data = json.loads(trace)
        s = data.get("summary") or {}
        out["trace"] = {"state": str(data.get("verdict") or "failed"), "criteria": s.get("criteria"),
                        "named": s.get("named"), "not_measured": s.get("not_measured")}
    return out


def gate(run: Path) -> dict[str, Any]:
    text = _text(run / "gate.txt")
    if text is None:
        return {"state": NOT_RUN}
    if "GATE PASSED" in text:
        return {"state": "passed"}
    return {"state": "failed", "said": "GATE FAILED" if "GATE FAILED" in text else "no verdict in its output"}


def acceptance(root: Path) -> dict[str, Any]:
    """The acceptance matrix's cells by state, as docs/acceptance.md records them, and its test modules."""
    text = _text(root / "docs" / "acceptance.md")
    tests = sorted(p.stem for p in (root / "tests" / "acceptance").glob("test_*.py"))
    if text is None:
        return {"state": NOT_RUN, "tests": tests}
    states: dict[str, int] = {}
    for m in CELL.finditer(text):
        state = m.group("state").strip().strip("*").strip() or NOT_RUN
        states[state] = states.get(state, 0) + 1
    return {"state": "read", "cells": sum(states.values()), "by_state": dict(sorted(states.items())), "tests": tests}


# -- browser tests and screenshots ----------------------------------------------------------------------------------

def _imports(path: Path, tests: Path) -> set[str]:
    names = {(a or b).split(".")[-1] for a, b in IMPORT.findall(path.read_text(encoding="utf-8", errors="replace"))}
    return {n for n in names if (tests / f"{n}.py").is_file()}


def browser_modules(root: Path) -> list[str]:
    """Every test module that drives Chrome: it imports the driver, or a test module that does (as ci_run)."""
    tests = root / "tests"
    memo: dict[str, bool] = {DRIVER: True}

    def drives(name: str, seen: set[str]) -> bool:
        if name not in memo:
            seen.add(name)
            memo[name] = any(d == DRIVER or (d not in seen and drives(d, seen))
                             for d in _imports(tests / f"{name}.py", tests))
        return memo[name]
    return sorted(p.stem for p in tests.glob("test_*.py") if drives(p.stem, set()))


def browser(root: Path, run: Path) -> list[dict[str, str]]:
    """Each browser module's state from a verbose run's output: a module with no line there was not run."""
    text = _text(run / "browser.txt") or ""
    seen: dict[str, set[str]] = {}
    for _, where, said in VERBOSE.findall(text):
        module = next((p for p in where.split(".") if p.startswith("test_")), where)   # tests.<module>.<Class>...
        seen.setdefault(module, set()).add(said)
    out = []
    for module in browser_modules(root):
        said = seen.get(module, set())
        state = ("failed" if said & {"FAIL", "ERROR"} else "passed" if "ok" in said else
                 "skipped" if said else NOT_RUN)
        out.append({"module": module, "state": state})
    return out


def screenshots(root: Path, shots: Path | None) -> dict[str, Any]:
    if shots is None or not shots.is_dir():
        return {"state": NOT_RUN, "shots": []}
    rows = []
    for png in sorted(shots.glob("*.png")):
        m = SHOT.match(png.name)
        where = png.relative_to(root).as_posix() if root in png.parents else png.name
        rows.append({"file": where, **(m.groupdict() if m else {"view": "unnamed", "persona": "", "theme": "",
                                                                 "width": ""})})
    return {"state": "taken" if rows else NOT_RUN, "shots": rows}


# -- the report -----------------------------------------------------------------------------------------------------

def revision(root: Path, given: str | None) -> str:
    if given:
        return given
    proc = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def gather(root: Path, run: Path, *, rev: str | None = None, shots: Path | None = None,
           date: str | None = None) -> dict[str, Any]:
    sha = revision(root, rev)
    short = sha[:8] if sha != "unknown" else sha
    if shots is None:
        shots = root / "docs" / "screenshots" / short
    return {"revision": sha, "short": short, "date": date or datetime.date.today().isoformat(),
            "suite": suite(run), "contract": contract(run), "gate": gate(run), "acceptance": acceptance(root),
            "browser": browser(root, run), "screenshots": screenshots(root, shots)}


def _count(value: Any) -> str:
    return NOT_RUN if value is None else str(value)


def browser_row(modules: list[dict[str, str]]) -> tuple[str, str]:
    """The summary row's state and details. Only a passed or failed module drove a browser: a module whose tests all
    skipped (no Chrome, or a test that skips itself) did not, so with none passed or failed the row is not run."""
    n = {k: sum(b["state"] == k for b in modules) for k in ("passed", "failed", "skipped", NOT_RUN)}
    state = "failed" if n["failed"] else "passed" if n["passed"] else NOT_RUN
    said = ", ".join(f"{v} {k}" for k, v in n.items() if v)
    return state, f"{said} of {len(modules)} modules" if said else "no browser test module"


def markdown(r: dict[str, Any]) -> str:
    s, c, a = r["suite"], r["contract"], r["acceptance"]
    lines = [f"# Results for {r['short']}", "", f"Revision `{r['revision']}`, reported {r['date']}. What has no "
             "output here reads *not run*: it was not run for this report, which is never a pass.", "",
             "| Part | State | Details |", "|---|---|---|"]
    detail = (NOT_RUN if s["state"] == NOT_RUN else
              f"{s['ran']} ran, {s['failures']} failures, {s['errors']} errors, {s['skipped']} skipped")
    lines.append(f"| Test suite | {s['state']} | {detail} |")
    lines.append(f"| Contract check | {c['check']['state']} | {c['check'].get('said', NOT_RUN)} |")
    t = c["trace"]
    lines.append(f"| Contract trace | {t['state']} | " + (NOT_RUN if t["state"] == NOT_RUN else
                 f"{_count(t.get('criteria'))} criteria, {_count(t.get('named'))} named, "
                 f"{_count(t.get('not_measured'))} not measured") + " |")
    lines.append(f"| Quality gate | {r['gate']['state']} | {r['gate'].get('said', '')} |")
    cells = ", ".join(f"{n} {k}" for k, n in a.get("by_state", {}).items()) or NOT_RUN
    lines.append(f"| Acceptance matrix | {a['state']} | {a.get('cells', 0) if a['state'] != NOT_RUN else NOT_RUN} "
                 f"cells: {cells}; {len(a['tests'])} acceptance test modules |")
    lines.append("| Browser tests | " + " | ".join(browser_row(r["browser"])) + " |")
    shots = r["screenshots"]
    lines.append(f"| Screenshots | {shots['state']} | {len(shots['shots'])} |")
    if s.get("failed"):
        lines += ["", "## Failed tests", ""] + [f"- `{n}`" for n in s["failed"]]
    lines += ["", "## Browser tests", "", "| Module | State |", "|---|---|"]
    lines += [f"| `{b['module']}` | {b['state']} |" for b in r["browser"]]
    lines += ["", "## Screenshots", ""]
    if shots["shots"]:
        lines += ["| View | Persona | Theme | Width | File |", "|---|---|---|---|---|"]
        lines += [f"| {x['view']} | {x['persona']} | {x['theme']} | {x['width']} | `{x['file']}` |"
                  for x in shots["shots"]]
    else:
        lines.append("Not run: no screenshots for this revision.")
    return "\n".join(lines) + "\n"


def to_html(md: str, title: str) -> str:
    """A self-contained HTML twin of the report: escaped text, tables as tables, no outside resource."""
    body, table = [], []

    def flush():
        if table:
            rows = [r for r in table if not re.fullmatch(r"\|[-| ]+\|", r)]
            cells = [[html.escape(c.strip()) for c in r.strip("|").split("|")] for r in rows]
            head = "".join(f"<th>{c}</th>" for c in cells[0])
            rest = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in cells[1:])
            body.append(f"<table><thead><tr>{head}</tr></thead><tbody>{rest}</tbody></table>")
            table.clear()
    for line in md.splitlines():
        if line.startswith("|"):
            table.append(line)
            continue
        flush()
        if line.startswith("#"):
            level = min(len(line) - len(line.lstrip("#")), 3)
            body.append(f"<h{level}>{html.escape(line.lstrip('#').strip())}</h{level}>")
        elif line.strip():
            body.append(f"<p>{html.escape(line)}</p>")
    flush()
    style = ("body{font:15px/1.5 system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem}"
             "table{border-collapse:collapse;margin:1rem 0}"
             "td,th{border:1px solid #ccc;padding:4px 8px;text-align:left}")
    return (f"<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>"
            f"<style>{style}</style></head><body>\n" + "\n".join(body) + "\n</body></html>\n")


def write(r: dict[str, Any], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    name = f"{r['date']}-{r['short']}"
    md = markdown(r)
    made = [out / f"{name}.md", out / f"{name}.html"]
    made[0].write_text(md, encoding="utf-8", newline="\n")
    made[1].write_text(to_html(md, f"Results for {r['short']}"), encoding="utf-8", newline="\n")
    index = out / "README.md"
    text = _text(index)
    if text is not None and re.search(r"(?m)^Latest: ", text):
        index.write_text(re.sub(r"(?m)^Latest: .*$", f"Latest: [{name}]({name}.md) ([HTML]({name}.html)).", text,
                                count=1), encoding="utf-8", newline="\n")
    return made


def run_contract(root: Path, run: Path) -> None:
    """Run the contract check and the trace on this checkout, keeping their outputs in the run folder."""
    run.mkdir(parents=True, exist_ok=True)
    for name, args in (("contract_check.txt", ["tools/contract_check.py", "contract/contract.json"]),
                       ("contract_trace.json", ["tools/contract_trace.py", "contract/contract.json", "--json"])):
        proc = subprocess.run([sys.executable, *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", check=False)
        (run / name).write_text(proc.stdout, encoding="utf-8")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="results_report", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="gather one revision's results and write the report")
    b.add_argument("--run", required=True, type=Path, help="the folder holding the run's outputs")
    b.add_argument("--rev", help="the revision the outputs are of (default: HEAD)")
    b.add_argument("--shots", type=Path, help="the screenshot folder (default: docs/screenshots/<short sha>)")
    b.add_argument("--out", type=Path, default=None, help="where to write (default: docs/results)")
    b.add_argument("--run-contract", action="store_true", help="run contract_check and contract_trace first")
    b.add_argument("--json", action="store_true", help="print the gathered results as JSON as well")
    args = ap.parse_args(argv)
    if args.run_contract:
        run_contract(root, args.run)
    result = gather(root, args.run, rev=args.rev, shots=args.shots)
    made = write(result, args.out or root / "docs" / "results")
    if args.json:
        print(json.dumps(result, indent=2))
    print("wrote " + ", ".join(p.name for p in made))
    return 0


if __name__ == "__main__":
    sys.exit(main())
