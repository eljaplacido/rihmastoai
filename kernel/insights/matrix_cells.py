"""The cells of Insights' perspective matrix (kernel/insights/matrix.py, FR-INS2-AC-2): one project, or one code area
of it, against one perspective, each read from the records the perspective's own area keeps.

- **security, CI/CD, maintenance, compliance, architecture**: the latest assessment's checks of that perspective
  (kernel/assess.py; the ids of kernel/assess_repo.PERSPECTIVES), its findings and their worst severity;
- **own tests**: the tests check's latest state as Health says it through its cause (kernel/health_causes.py: a
  setup gap is not measured, never failing), else whether a test command is stated at all;
- **infra / IT**: the project's IT check set (kernel/itops.py ``check_set``), enabled of total and failing; inside a
  project, the parts its files say it runs in that area (kernel/insights_infra.py);
- **spec & trace**: the alignment's last read (``alignment/scan.json``), the contract's criteria proven of total
  (kernel/status.py ``evidence``) and the project's own stated requirements that name a test.

A cell is the scorecard's (kernel/scorecard.py): ``state``, ``label``, ``count``, ``reason`` (also ``why``), an
``evidence_href`` that is always a cockpit link, ``fix`` (a fix id of kernel/fixes_hub.py, when Rihma has one) and
``op`` (the operation that sets it up). A perspective never set up is ``gap``, said "not set up"; not measured is
never 0. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.scorecard import STATES, href

ASSESSED = ("security", "cicd", "maintenance", "compliance", "architecture")
SERIOUS = ("critical", "high")
SEVERITY = ("critical", "high", "medium", "low", "info")
NOT_SET_UP = "not set up"


def cell(state: str, label: str = "", *, ev: str, reason: str = "", count: int | None = None,
         fix: str | None = None, op: str | None = None) -> dict[str, Any]:
    said = str(reason)[:300]
    return {"state": state, "label": label or STATES[state]["word"], "count": count, "reason": said, "why": said,
            "evidence_href": ev, "fix": fix, "op": op}


def fix_of(fixes: list[dict[str, Any]], pid: str, ops: tuple[str, ...], check: str | None = None) -> str | None:
    """The id of Rihma's fix on this project whose operation sets the perspective up (or acts on its check)."""
    for f in fixes:
        target = str(((f.get("args") or {}).get(pid) or {}).get("check") or "")
        if pid in (f.get("projects") or []) and (f["op"] in ops or bool(check and target.startswith(check))):
            return str(f["id"])
    return None


def _inside(area: str | None, rel: str) -> bool:
    if area is None:
        return True
    return ("/" not in rel) if area == "(top level)" else rel.startswith(area.rstrip("/") + "/")


def place(areas: list[str], rel: str) -> str | None:
    """The area a file is in: the longest area that is a prefix of its path, the top level for a file at the root."""
    if "/" not in rel:
        return "(top level)" if "(top level)" in areas else None
    found = [a for a in areas if a != "(top level)" and rel.startswith(a.rstrip("/") + "/")]
    return max(found, key=len, default=None)


def evidence_file(check: dict[str, Any]) -> str | None:
    ev = (check.get("evidence") or [None])[0]
    return str(ev["file"]) if isinstance(ev, dict) and ev.get("file") else None


def _never(pid: str, label: str, ev: str, fixes: list[dict[str, Any]], has_code: bool) -> dict[str, Any]:
    if not has_code:
        return cell("na", ev=ev, reason="no code to assess yet: attach or adopt its repository first")
    return cell("gap", NOT_SET_UP, ev=ev, op="run_assessment", fix=fix_of(fixes, pid, ("run_assessment",)),
                reason=f"never assessed: nothing has read its {label.lower()} yet; run the assessment")


def _severity_rank(c: dict[str, Any]) -> int:
    return SEVERITY.index(c["severity"]) if c.get("severity") in SEVERITY else len(SEVERITY)


def _mine(record: dict[str, Any], key: str, area: str | None, areas: list[str] | None) -> list[dict[str, Any]]:
    """The record's checks of one perspective, in one area when given (the area its evidence file is in)."""
    mine = [c for c in record.get("checks") or [] if c.get("perspective") == key]
    if area is None:
        return mine
    return [c for c in mine if (f := evidence_file(c)) and place(areas or [], f) == area]


def assessed(project: Any, record: dict[str, Any] | None, key: str, label: str, *, fixes: list[dict[str, Any]],
             has_code: bool, area: str | None = None, areas: list[str] | None = None) -> dict[str, Any]:
    """One assessment perspective: its findings (in one area, when given), worst severity first."""
    pid = project.pid
    ev = href(pid, "assessment")
    if record is None:
        return _never(pid, label, ev, fixes, has_code)
    mine = _mine(record, key, area, areas)
    failed = sorted((c for c in mine if c.get("verdict") == "failed"), key=_severity_rank)
    aid = record.get("id") or "the latest assessment"
    if failed:
        sev = str(failed[0].get("severity") or "")
        return cell("failing" if sev in SERIOUS else "look", f"{len(failed)} found", count=len(failed), ev=ev,
                    reason=f"{len(failed)} finding(s) in {aid}; worst {sev or 'unrated'}: {failed[0].get('title')}")
    if area is not None:
        return cell("ok", "none here", ev=ev, reason=f"no {label.lower()} finding of {aid} points into {area}")
    if any(c.get("verdict") == "passed" for c in mine):
        return cell("ok", ev=ev, reason=f"every {label.lower()} check of {aid} that could measure passed")
    return cell("not_measured", ev=ev,
                reason=f"{aid} could not measure its {label.lower()}: the files do not show it")


def tests(project: Any, *, fixes: list[dict[str, Any]], has_code: bool) -> dict[str, Any]:
    """The tests check's latest state as Health says it, else whether a test command is stated."""
    from kernel import insights_facts, runner_record

    pid = project.pid
    if not has_code:
        return cell("na", ev=href(pid, "checks"), reason="no code yet, so no tests to run")
    row = next((r for r in insights_facts.health_rows(project) if r["kind"] == "tests"), None)
    fix = fix_of(fixes, pid, ("map_runner",), check="tests")
    if row is not None:
        label = {"failing": "failing", "look": "needs a look", "not_measured": "not measured",
                 "gap": NOT_SET_UP, "ok": "passing"}.get(row["state"], row["state"])
        return cell(row["state"] if row["state"] in STATES else "not_measured", label, ev=row["href"], fix=fix,
                    op="map_runner" if row["state"] in ("not_measured", "gap") else None,
                    reason=f"{row['cause'] or 'tests'}: {row['said']}" + (f" Fix: {row['fix_said']}"
                                                                          if row["fix_said"] else ""))
    stated = runner_record.places(project, look=False)
    if stated:
        return cell("gap", NOT_SET_UP, ev=href(pid, "checks"), op="enable_check", fix=fix,
                    reason="a test command is stated, but no tests check runs it: turn the tests check on")
    return cell("gap", NOT_SET_UP, ev=href(pid, "checks"), op="map_runner", fix=fix,
                reason="no test command is stated and no tests check runs: map the project's own test runner")


def infra(project: Any, *, fixes: list[dict[str, Any]]) -> dict[str, Any]:
    """The project's IT check set: enabled of total, and any failing."""
    from kernel import itops

    pid = project.pid
    ev = href(pid, "itops")
    got = itops.check_set(project)
    rows = got.get("checks") or []
    if not rows:
        return cell("na", ev=ev, reason=got.get("line") or "nothing of this project runs where IT checks it")
    on = [r for r in rows if r.get("enabled")]
    failing = [r for r in on if r.get("state") == "failed"]
    fix = fix_of(fixes, pid, ("apply_it_checks", "set_it_types"))
    if failing:
        return cell("failing", f"{len(failing)} failing", count=len(failing), ev=ev, fix=fix,
                    reason=f"{len(on)} of {len(rows)} IT checks on; failing: "
                           + ", ".join(str(r.get("label")) for r in failing[:3]))
    if len(on) < len(rows):
        return cell("gap", f"{len(on)} of {len(rows)} on", count=len(rows) - len(on), ev=ev, fix=fix,
                    op="apply_it_checks", reason=f"{len(rows) - len(on)} IT check(s) its kind should have are off")
    ran = [r for r in on if r.get("state") not in ("not run yet", "not enabled")]
    if not ran:
        return cell("not_measured", f"{len(on)} on, not run", ev=ev, reason="its IT checks are on and have not run")
    return cell("ok", f"{len(on)} of {len(rows)} on", ev=ev, reason=got.get("line") or "every IT check passes")


def infra_area(project: Any, area: str) -> dict[str, Any]:
    """The parts the project's files say it runs from this area: checked, unchecked, or with a finding."""
    from kernel import insights_infra

    ev = href(project.pid, "itops")
    parts = [c for c in insights_infra.read(project)["components"] if c["kind"] != "doc"
             and any(_inside(area, d + "/x") for d in (c["dirs"] or [c["folder"]]))]
    if not parts:
        return cell("na", ev=ev, reason=f"nothing in {area} is deployed anywhere Rihmasto can see")
    bad = [c for c in parts if c["stub"] or c["findings"]]
    unchecked = [c for c in parts if c["checked"]["state"] == "unchecked"]
    if bad:
        return cell("look", f"{len(bad)} to change", count=len(bad), ev=ev,
                    reason=f"{bad[0]['label']}: " + (bad[0]["findings"][0]["title"] if bad[0]["findings"]
                                                       else "a placeholder in its files"))
    if unchecked:
        return cell("gap", f"{len(unchecked)} unchecked", count=len(unchecked), ev=ev, op="apply_it_checks",
                    reason=f"nothing checks {unchecked[0]['label']}")
    return cell("ok", f"{len(parts)} checked", ev=ev, reason=f"every part run from {area} is checked")


def _traced(scan: Any, criteria: list[dict[str, Any]], native: list[dict[str, Any]]) -> tuple[str, int, int]:
    """What is traced, said; how many are untraced (alignment gaps, stated requirements naming no test); proven."""
    gaps = int((((scan or {}).get("proposal") or {}).get("counts") or {}).get("gaps") or 0)
    proven = sum(1 for c in criteria if c["state"] == "verified")
    named = sum(1 for r in native if r.get("tests"))
    said = [f"{proven} of {len(criteria)} criteria proven" if criteria else None,
            f"{named} of {len(native)} stated requirements name a test" if native else None,
            f"{gaps} gap(s) in the alignment's last read" if gaps else None]
    reason = "; ".join(s for s in said if s) or "the alignment's last read found nothing to trace"
    return reason, gaps + (len(native) - named), proven


def trace(project: Any, *, fixes: list[dict[str, Any]], has_code: bool) -> dict[str, Any]:
    """The alignment's read, the contract's criteria proven and the stated requirements that name a test."""
    from kernel import status

    pid = project.pid
    ev = href(pid, "align")
    scan = project.read("alignment/scan.json", None)
    criteria = status.evidence(project)
    native = [r for r in (project.read("native_read.json", None) or {}).get("requirements") or []]
    if not isinstance(scan, dict) and not criteria and not native:
        if not has_code:
            return cell("na", ev=ev, reason="no code and no contract yet: nothing to trace")
        return cell("gap", NOT_SET_UP, ev=ev, op="align_scan", fix=fix_of(fixes, pid, ("align_scan",)),
                    reason="nothing traced yet: read its repository for alignment")
    reason, short, proven = _traced(scan, criteria, native)
    if short or (criteria and proven < len(criteria)):
        return cell("look", f"{short} untraced" if short else f"{proven} of {len(criteria)} proven", count=short,
                    ev=ev, reason=reason, fix=fix_of(fixes, pid, ("align_scan",)))
    return cell("ok", ev=ev, reason=reason)


def trace_area(project: Any, area: str) -> dict[str, Any]:
    """The project's own stated requirements whose source is in this area, and how many name a test."""
    native = [r for r in (project.read("native_read.json", None) or {}).get("requirements") or []
              if r.get("path") and _inside(area, str(r["path"]))]
    ev = href(project.pid, "align")
    if not native:
        return cell("na", ev=ev, reason=f"no requirement the project states has its source in {area}")
    named = sum(1 for r in native if r.get("tests"))
    state = "ok" if named == len(native) else "look"
    return cell(state, f"{named} of {len(native)} tested", count=len(native) - named, ev=ev,
                reason=f"{named} of {len(native)} requirements stated in {area} name a test")


def tests_area(project: Any, area: str, whole: dict[str, Any]) -> dict[str, Any]:
    """A test folder carries the project's tests cell; any other area has none of its own."""
    leaf = area.rstrip("/").rsplit("/", 1)[-1].lower()
    if leaf in ("test", "tests", "spec", "specs", "__tests__") or leaf.endswith("_test") or leaf.endswith("tests"):
        return whole
    return cell("na", ev=whole["evidence_href"],
                reason="the tests run for the whole project, not per area: see the whole project's row")


__all__ = ["ASSESSED", "NOT_SET_UP", "assessed", "cell", "fix_of", "infra", "infra_area", "place", "tests",
           "tests_area", "trace", "trace_area"]
