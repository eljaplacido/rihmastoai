"""Two more of a project's own sources (FR-SRP1): a markdown report's verdict table read as test results, and a JSON
or YAML task list read as tasks. kernel/native_readers.py keeps the other readers; kernel/native_sources.py maps
them (adapters ``report_table`` and ``records``) and kernel/native_detect.py proposes them by rule.

- ``report_table(text, path)``: every markdown table with a name column (test, check, gate, case, scenario,
  criterion, name, item) and a verdict column (verdict, result, status, outcome, pass/fail): each row a case with its
  name, its section as suite, its status (PASS, FAIL, OK, a tick or a cross, "not run": passed, failed, skipped,
  or not said) and its line; refused with why when the file holds no such table;
- ``task_records(text, path, mapping)``: a JSON or YAML list of tasks, or ``{tasks: [...]}``: each with its title,
  status, done, id, line, what it depends on, its files, its criteria and its requirements;
- ``report_proposals`` and ``task_record_proposals``: what detection proposes from the repository's files.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from kernel import native_readers as nr

NAME_COLS = ("test", "check", "gate", "case", "scenario", "criterion", "name", "item", "test case", "requirement")
VERDICT_COLS = ("verdict", "result", "status", "outcome", "pass/fail", "passed", "state")
PASS_MARKS = ("✅", "✔", "✓", "\U0001f7e2")
FAIL_MARKS = ("❌", "✖", "✗", "\U0001f534", "⛔")
WARN_MARKS = ("⚠",)
SKIP_WORDS = ("not run", "n/a", "na", "-", "blocked", "deferred", "untested", "not tested", "manual")
REPORT_NAMES = re.compile(r"(?i)(^|/)([^/]*(report|results?|verdicts?)[^/]*|gates?[^/]*)\.md$")
TASK_FILES = re.compile(r"(?i)(^|/)(tasks?|backlog|todo|work[-_]?items?)\.(json|ya?ml)$|(^|/)tasks/[^/]+\.json$")
DEPENDS_KEYS = ("depends_on", "dependencies", "depends", "needs", "blocked_by", "after")
FILES_KEYS = ("files", "paths", "touches")
CRITERIA_KEYS = ("acceptance", "acceptance_criteria", "criteria", "done_when")
REQ_KEYS = ("requirements", "requirement", "req", "reqs", "satisfies")
MIN_ROWS = 2


def _verdict(cell: str) -> str:
    """A verdict cell in one word: passed, failed, skipped or not said."""
    raw = re.sub(r"[*_`]", "", cell or "").strip()
    if any(raw.startswith(m) or raw.endswith(m) for m in FAIL_MARKS):
        return "failed"
    if any(raw.startswith(m) or raw.endswith(m) for m in PASS_MARKS):
        return "passed"
    if any(raw.startswith(m) for m in WARN_MARKS):
        return "not said"
    low = re.sub(r"[^\w/ -]", "", raw.lower()).strip()
    first = low.split(" ")[0] if low else ""
    if low in SKIP_WORDS or low.startswith("not run"):
        return "skipped"
    word = nr.verdict_word(first)
    return word if word != "not said" else nr.verdict_word(low)


def _col(head: list[str], names: tuple[str, ...]) -> int | None:
    low = [re.sub(r"[*_`]", "", x).strip().lower() for x in head]
    return next((i for n in names for i, x in enumerate(low) if x == n or x.startswith(n + " ")), None)


def _table(lines: list[str], start: int, suite: str | None, path: str) -> tuple[list[dict[str, Any]], int]:
    """The cases of the table whose header is at ``start``, and the line after it."""
    head = nr._cells(lines[start])
    name, verdict = _col(head, NAME_COLS), _col(head, VERDICT_COLS)
    i, out = start + 2, []
    while i < len(lines) and nr._ROW.match(lines[i]):
        cells = nr._cells(lines[i])
        if name is not None and verdict is not None and verdict != name and len(cells) > max(name, verdict):
            label = nr._clean(cells[name])
            if label:
                out.append({"name": label[:300], "suite": suite, "status": _verdict(cells[verdict]), "path": path,
                            "line": i + 1})
        i += 1
    return out, i


def report_table(text: str, path: str) -> dict[str, Any]:
    """A markdown report's verdict tables as test results; SourceUnreadable when it holds none."""
    if len(text or "") > nr.MAX_TEXT:
        raise nr.SourceUnreadable(f"{path}: a report is read up to {nr.MAX_TEXT // (1024 * 1024)} MB")
    lines, cases, suite, i = (text or "").splitlines(), [], None, 0
    while i + 1 < len(lines):
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", lines[i])
        if heading:
            suite = heading.group(1)[:120]
        if nr._ROW.match(lines[i]) and nr._SEP.match(lines[i + 1]):
            got, i = _table(lines, i, suite, path)
            cases += got
            continue
        i += 1
    if not cases:
        raise nr.SourceUnreadable(f"{path}: no table with a name column ({', '.join(NAME_COLS[:6])}...) and a "
                                  f"verdict column ({', '.join(VERDICT_COLS[:5])}) was found")
    counts = {w: sum(1 for c in cases if c["status"] == w) for w in ("passed", "failed", "skipped", "not said")}
    return {"format": "report_table", "cases": cases[:nr.MAX_RECORDS * 4], "counts": counts}


def _first(o: dict[str, Any], keys: tuple[str, ...]) -> Any:
    low = {str(k).lower(): k for k in o}
    return next((o[low[k]] for k in keys if k in low), None)


def _words(v: Any) -> list[str]:
    items = v if isinstance(v, list) else [v] if v not in (None, "", {}) else []
    return [str(x).strip()[:200] for x in items if isinstance(x, (str, int)) and str(x).strip()][:50]


def task_records(text: str, path: str, mapping: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """A JSON or YAML list of tasks (or ``{tasks: [...]}``) as tasks, each with its path and line."""
    objs = nr.objects(text, path)
    m = dict(mapping or {}) or nr.guess_mapping(objs)
    if not objs or not (m.get("title") or m.get("id")):
        raise nr.SourceUnreadable(f"{path}: no list of tasks with an id or a title was found")
    lines, at, out = (text or "").splitlines(), 1, []
    for o in objs:
        ref, title = nr._text(nr._field(o, m, "id")), nr._text(nr._field(o, m, "title"))
        if ref or title:
            task = _task(o, m, ref, title, path, _where(o, lines, ref or title, path, at))
            at = task["line"] + 1
            out.append(task)
    return out[:nr.MAX_RECORDS]


def _where(o: dict[str, Any], lines: list[str], said: str, path: str, at: int) -> int:
    """The line a record starts on: kept by the reader, else found from ``at`` on (a JSON id in its quotes)."""
    if o.get("__line__"):
        return int(o["__line__"])
    return nr._line_of(lines, said if path.endswith((".yaml", ".yml")) else f'"{said}"', at)


def _task(o: dict[str, Any], m: dict[str, str], ref: str, title: str, path: str, line: int) -> dict[str, Any]:
    status = nr._text(nr._field(o, m, "status")) or "not said"
    return {"title": (title or ref)[:300], "status": status[:60],
            "done": bool(nr.DONE.match(status)) or status.startswith(PASS_MARKS), "ref": ref[:40] or None,
            "path": path, "line": line, "depends_on": _words(_first(o, DEPENDS_KEYS)),
            "files": _words(_first(o, FILES_KEYS)), "criteria": _words(_first(o, CRITERIA_KEYS)),
            "requirements": _words(_first(o, REQ_KEYS))}


def _looks_like_tasks(objs: list[dict[str, Any]]) -> bool:
    m = nr.guess_mapping(objs)
    return bool(m.get("id") and m.get("title") and m.get("status"))


def wanted(files: list[str], limit: int) -> list[str]:
    """The report and task-list files detection reads, to fetch them in one batch with the others."""
    return sorted(f for f in files if REPORT_NAMES.search(f) or TASK_FILES.search(f))[:limit]


def report_proposals(src: Any, files: list[str], budget: list[int]) -> list[dict[str, Any]]:
    """Markdown reports named so (``*report*``, ``*results*``, ``*verdict*``, ``gates*``) with a verdict table of
    two rows or more: each a results source read with ``report_table``."""
    from kernel.native_detect import _skipped, _text

    out = []
    for rel in sorted(f for f in files if REPORT_NAMES.search(f) and not _skipped(f)):
        if budget[0] <= 0:
            break
        budget[0] -= 1
        text = _text(src, rel)
        try:
            got = report_table(text, rel) if text else None
        except nr.SourceUnreadable:
            got = None
        if got and len(got["cases"]) >= MIN_ROWS:
            c = got["counts"]
            out.append({"kind": "results", "adapter": "report_table", "glob": rel, "mapping": {}, "files": 1,
                        "sample": f"{c['passed']} passed, {c['failed']} failed",
                        "why": f"{rel} keeps a verdict table of {len(got['cases'])} row(s) (a report's table of "
                               "checks and their verdicts)"})
    return out


def adapter_for(kind: str, glob: str) -> str | None:
    """The adapter a glob given in words reads with: a markdown report as a verdict table, a JSON or YAML list as
    task records; None leaves the kind's first."""
    low = glob.lower()
    if kind == "results" and low.endswith(".md"):
        return "report_table"
    if kind == "tasks" and low.endswith((".json", ".yaml", ".yml")):
        return "records"
    return None


def task_record_proposals(src: Any, files: list[str], budget: list[int]) -> list[dict[str, Any]]:
    """JSON or YAML task lists (``tasks.json``, ``backlog.yaml``, ``*/tasks/*.json``) whose records have an id, a
    title and a status: each a tasks source read with ``records``; sibling files of one folder are one source."""
    from kernel.native_detect import _objects, _skipped

    by_folder: dict[str, list[tuple[str, int]]] = {}
    for rel in sorted(f for f in files if TASK_FILES.search(f) and not _skipped(f)):
        if budget[0] <= 0:
            break
        budget[0] -= 1
        objs = _objects(src, rel)
        if objs and _looks_like_tasks(objs):
            by_folder.setdefault(str(PurePosixPath(rel).parent), []).append((rel, len(objs)))
    out = []
    for folder, found in sorted(by_folder.items()):
        base = "" if folder == "." else folder + "/"
        glob = found[0][0] if len(found) == 1 else f"{base}*{PurePosixPath(found[0][0]).suffix}"
        n = sum(k for _, k in found)
        out.append({"kind": "tasks", "adapter": "records", "glob": glob, "mapping": {}, "files": len(found),
                    "sample": found[0][0], "why": f"{glob} keeps {n} task record(s), each with an id, a title and "
                                                  "a status"})
    return out


__all__ = ["REPORT_NAMES", "TASK_FILES", "report_proposals", "report_table", "task_record_proposals", "task_records",
           "wanted"]
