"""How ready a project is, area by area: what it has now against what it should have (FR-STA1-AC-24).

``readiness(project, scan=None)`` reads six areas from the records Rihmasto already keeps, by rule:

- **tests**: the project's own test results as last read (kernel/native_sources.py), else its mapped test roots,
  else the test commands the latest assessment's inventory found;
- **ci**: the CI files the scan read; **deploy**: the deploy targets its files declare;
- **docs**: the delivery documents the scan found (README, DEPLOY, ARCHITECTURE, RUNBOOK ...);
- **security**: the latest assessment's failed security checks;
- **structure**: its own work list, owners and decisions (what the scan says is missing).

Each area is ``{id, label, now: {state, line, at}, should: {line, scope}, gap, evidence, fix: {op, args, label}}``.
A state is ``ok``, ``look``, ``failing`` or ``not_measured``; what was never read is not measured, never 0 and never
failed. What it should have comes from a platform-wide table by maturity (``SHOULD``, said as "platform default");
a project may set its own in ``meta.expectations[area]`` (said as "this project"). Each fix is an operation that
exists (scan_project, map_source, read_sources, run_assessment, align_scan, file_change). Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

AREAS = (("tests", "Tests"), ("ci", "CI"), ("deploy", "Deploy"), ("docs", "Documents"), ("security", "Security"),
         ("structure", "Structure"))
STRICT = {"pilot", "production"}
SHOULD = {   # area -> (for explore/demo, for pilot/production): the platform-wide default
    "tests": ("a test command that runs", "its tests run and pass, with results read"),
    "ci": ("CI is optional", "a CI workflow that runs the tests on every change"),
    "deploy": ("a deploy target is optional", "a declared deploy target"),
    "docs": ("a README", "a README and a DEPLOY or RUNBOOK document"),
    "security": ("no critical security finding", "no open security finding"),
    "structure": ("its own work list", "its own work list, owners and a decisions log"),
}
SCAN_FIX = {"op": "scan_project", "args": {}, "label": "Scan this project"}
ASSESS_FIX = {"op": "run_assessment", "args": {}, "label": "Assess it"}


def _should(project: Any, area: str) -> dict[str, str]:
    own = ((project.meta.get("expectations") or {}) if isinstance(project.meta.get("expectations"), dict) else {})
    if str(own.get(area) or "").strip():
        return {"line": str(own[area])[:200], "scope": "project", "said": "this project"}
    strict = str(project.meta.get("maturity") or "demo") in STRICT
    return {"line": SHOULD[area][1 if strict else 0], "scope": "platform", "said": "platform default"}


def _row(project: Any, area: str, label: str, state: str, line: str, *, at: Any = None, gap: bool = False,
         evidence: list[str] | None = None, fix: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": area, "label": label, "now": {"state": state, "line": line, "at": at},
            "should": _should(project, area), "gap": gap and state != "not_measured", "evidence": evidence or [],
            "fix": fix}


def _assessment(project: Any) -> dict[str, Any] | None:
    from kernel import assess

    try:
        return assess.load(project)
    except (LookupError, OSError, ValueError, KeyError):
        return None


def _failed_results(results: list[dict[str, Any]]) -> list[str]:
    bad_words = {"fail", "failed", "error", "red"}
    return [str(r.get("name") or r.get("id") or "?") for r in results
            if str(r.get("status") or r.get("verdict") or "").lower() in bad_words]


def _tests_from_assessment(rec: dict[str, Any] | None) -> tuple[str, str, Any, list[str], dict[str, Any] | None]:
    if rec is None:
        return "not_measured", "not read yet: no test results, mapped tests or assessment", None, [], ASSESS_FIX
    tests = (rec.get("inventory") or {}).get("tests") or []
    if not tests:
        return "look", "no test command found by the assessment", rec.get("at"), [], \
            {"op": "file_change", "args": {"text": "Add a test command and its first tests"}, "label": "File it"}
    said = [str(t.get("command") or t.get("framework") or t) if isinstance(t, dict) else str(t) for t in tests]
    return "look", f"the assessment found {len(said)} test command{'s' * (len(said) != 1)}; their results are not read", \
        rec.get("at"), said[:5], {"op": "map_source", "args": {}, "label": "Map its tests"}


def _tests(project: Any, rec: dict[str, Any] | None) -> tuple[str, str, Any, list[str], dict[str, Any] | None]:
    from kernel import native_sources

    applies = native_sources.applies(project)
    got = native_sources.latest_read(project) if applies else {}
    results = got.get("results") or []
    if results:
        bad = _failed_results(results)
        if bad:
            return "failing", f"{len(bad)} of {len(results)} test results fail", got.get("at"), bad[:10], \
                {"op": "read_sources", "args": {}, "label": "Read its results again"}
        return "ok", f"{len(results)} test results read, none failing", got.get("at"), [], None
    roots = native_sources.mapped_roots(project) if applies else []
    if roots:
        return "look", f"{len(roots)} test root{'s' * (len(roots) != 1)} mapped; no results read yet", None, \
            [str(r.get("root") or "") for r in roots[:5]], {"op": "read_sources", "args": {}, "label": "Read them"}
    return _tests_from_assessment(rec)


def _is_sec_failure(c: dict[str, Any]) -> bool:
    return c.get("verdict") == "failed" and (c.get("perspective") == "security" or "secur" in str(c.get("key") or ""))


def _security(rec: dict[str, Any] | None) -> tuple[str, str, Any, list[str], dict[str, Any] | None]:
    if rec is None:
        return "not_measured", "not assessed yet", None, [], ASSESS_FIX
    bad = [c for c in rec.get("checks") or [] if _is_sec_failure(c)]
    worst = [c for c in bad if str(c.get("severity") or "").lower() in ("critical", "high", "blocker")]
    ev = [str(c.get("title") or c.get("key"))[:80] for c in (worst or bad)[:5]]
    if worst:
        return ("failing", f"{len(worst)} critical or high security finding{'s' * (len(worst) != 1)}",
                rec.get("at"), ev, ASSESS_FIX)
    if bad:
        return ("look", f"{len(bad)} security finding{'s' * (len(bad) != 1)}, none critical",
                rec.get("at"), ev, ASSESS_FIX)
    return "ok", "no security finding in the latest assessment", rec.get("at"), [], None


def _scan_ci(scan: dict[str, Any]) -> tuple[str, str, list[str], dict[str, Any] | None]:
    files = [f for c in scan.get("ci") or [] for f in c.get("files") or []]
    if files:
        return "ok", f"CI declared: {', '.join(files[:3])}", files[:5], None
    return "look", "no CI workflow in its files", [], {"op": "file_change", "args": {
        "text": "Add a CI workflow that runs the tests on every change"}, "label": "File it"}


def _scan_deploy(scan: dict[str, Any]) -> tuple[str, str, list[str], dict[str, Any] | None]:
    labels = sorted({str(d.get("label")) for d in scan.get("deploy") or [] if d.get("label")})
    if labels:
        return "ok", f"deploys to {', '.join(labels)}", labels, None
    return "look", "no deploy target declared in its files", [], {"op": "file_change", "args": {
        "text": "Declare where it deploys (infrastructure as code or a DEPLOY.md)"}, "label": "File it"}


def _scan_docs(project: Any, scan: dict[str, Any]) -> tuple[str, str, list[str], dict[str, Any] | None]:
    st = scan.get("structure") or {}
    have = sorted({k for d in st.get("docs") or [] for k in (d.get("files") or {})})
    strict = str(project.meta.get("maturity")) in STRICT
    enough = "README" in have and (bool({"DEPLOY", "RUNBOOK"} & set(have)) or not strict)
    line = f"documents: {', '.join(have)}" if have else "no delivery document"
    fix = (None if enough else
           {"op": "file_change", "args": {"text": "Add a README and a DEPLOY.md"}, "label": "File it"})
    return ("ok" if enough else "look"), line, have, fix


def _scan_structure(scan: dict[str, Any]) -> tuple[str, str, list[str], dict[str, Any] | None]:
    gaps = [m for m in scan.get("missing") or [] if m.get("key") in ("work", "owners", "decisions")]
    if not gaps:
        return "ok", "its own work list, owners and decisions are kept", [], None
    what = "; ".join(m["what"] for m in gaps)
    text = "Add " + "; ".join(m["what"].removeprefix("no ") for m in gaps)
    return "look", what, [m["key"] for m in gaps], {"op": "file_change", "args": {"text": text}, "label": "File it"}


def _area_row(project: Any, scan: dict[str, Any] | None, rec: dict[str, Any] | None, area: str,
              label: str) -> dict[str, Any]:
    if area == "tests":
        state, line, at, ev, fix = _tests(project, rec)
    elif area == "security":
        state, line, at, ev, fix = _security(rec)
    elif scan is None:
        state, line, at, ev, fix = "not_measured", "never scanned: its files are not read yet", None, [], SCAN_FIX
    else:
        readers = {"ci": lambda: _scan_ci(scan), "deploy": lambda: _scan_deploy(scan),
                   "docs": lambda: _scan_docs(project, scan), "structure": lambda: _scan_structure(scan)}
        state, line, ev, fix = readers[area]()
        at = scan.get("at")
    return _row(project, area, label, state, line, at=at, gap=state in ("look", "failing"), evidence=ev, fix=fix)


def _first_area(rows: list[dict[str, Any]]) -> str | None:
    for pred in (lambda r: r["now"]["state"] == "failing", lambda r: r["gap"],
                 lambda r: r["now"]["state"] == "not_measured"):
        hit = next((r for r in rows if pred(r)), None)
        if hit is not None:
            return hit["id"]
    return None


def readiness(project: Any, scan: dict[str, Any] | None = None) -> dict[str, Any]:
    """The six areas, now against what they should be; never scanned and never assessed is all not measured."""
    from kernel import project_scan

    scan = scan if scan is not None else project_scan.latest(project)
    rec = _assessment(project)
    rows = [_area_row(project, scan, rec, area, label) for area, label in AREAS]
    return {"project": project.pid, "areas": rows, "first": _first_area(rows),
            "maturity": str(project.meta.get("maturity") or "demo"),
            "measured": sum(1 for r in rows if r["now"]["state"] != "not_measured")}


__all__ = ["AREAS", "SHOULD", "readiness"]
