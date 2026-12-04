"""Test results imported from another machine reach Health (FR-HLT2), with where and when they were produced.

A results file produced elsewhere (a nightly gate on a build host) was kept by kernel/native_tests.py
``import_results`` and read only by the project's own sources: Health's tests check ran or detected a command here,
so a project whose tests run elsewhere stayed not measured, or failed, and its scheduled run said "not measured"
over anything imported. Here:

- ``latest(project)``: the newest imported run;
- ``as_result(project, run)``: Health's result from it: passed or failed as the run says (a run with no counts stays
  not measured), ``imported from <machine>, produced <when>: <counts>``, the failing cases as evidence, and
  ``imported`` {run, machine, produced_at, by}. Results produced (or, when no time is given, imported) more than
  ``STALE_DAYS`` days ago are not measured with the cause ``tests_imported_stale``, saying so; none imported is not
  measured with why;
- ``after_import(project, run, ...)``: the project's enabled tests check takes it, or, when none is on, the check
  ``tests`` is enabled with ``{"source": "imported"}``, signed by the importer and said in the answer; the result is
  recorded through kernel/checks/store.py ``record(..., via="import")`` with the machine it was produced on, so
  Health, the check's incident and what a failure does all move at once.

kernel/checks/suite.py's tests check answers ``as_result(latest)`` when its ``source`` is ``imported``, or when no
command is stated here and the project's runner record says its tests run elsewhere: a scheduled run never writes a
local "not measured" over imported results.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.checks import not_measured, result

STALE_DAYS = 14
SOURCE = "imported"


def latest(project: Any) -> dict[str, Any] | None:
    """The newest run imported from another machine, or None."""
    from kernel import native_tests

    found = [r for r in native_tests.runs(project) if r.get("from") == "imported"]
    return found[-1] if found else None


def _age_days(project: Any, stamp: Any) -> float | None:
    try:
        then = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        now = dt.datetime.fromisoformat(project.factory.clock.stamp().replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=dt.UTC)
    return (now - then).total_seconds() / 86400


def provenance(run: dict[str, Any]) -> dict[str, Any]:
    by = run.get("by") or {}
    return {"run": run.get("id"), "machine": run.get("machine") or "another machine",
            "produced_at": run.get("produced_at"), "imported_at": run.get("at"), "by": by.get("person")}


def as_result(project: Any, run: dict[str, Any] | None) -> dict[str, Any]:
    """Health's result from an imported run (see the module's words)."""
    from kernel import native_tests

    if run is None:
        return not_measured("no test results were imported for this project: import a results file produced where "
                            "its tests run (its own sources, Import results), or state a command that runs here")
    said = provenance(run)
    when = run.get("produced_at") or run.get("at")
    head = f"imported from {said['machine']}, produced {when or 'at a time not said'}"
    counts = run.get("counts") or {}
    lines = [native_tests.line(run)] + [f"failed: {c.get('name')}" for c in run.get("cases") or []
                                        if c.get("status") in ("failed", "error")][:20]
    age = _age_days(project, when)
    if age is not None and age > STALE_DAYS:
        return not_measured(f"{head}: older than {STALE_DAYS} days ({int(age)} days), so it no longer says how the "
                            "tests stand", lines, cause="tests_imported_stale", imported=said, counts=counts)
    verdict = run.get("verdict")
    if verdict not in ("passed", "failed"):
        return not_measured(f"{head}: the file gave no counts", lines, imported=said)
    summary = f"{head}: {native_tests._counts_line(counts)}"
    extra = {"cause": "tests_failing"} if verdict == "failed" else {}
    return result(verdict, summary, lines, counts=counts, imported=said, **extra)


def _tests_key(project: Any) -> str | None:
    from kernel.checks import store as cstore

    return next((k for k, e in sorted(cstore.enabled(project).items()) if e.get("kind") == "tests"), None)


def after_import(project: Any, run: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """The imported run recorded on Health's tests check (enabled first when none is on), signed by the importer:
    ``{check, verdict, enabled_now, said}``; a persona that may not set the tests check is said, never raised."""
    from kernel.canon import DecisionRefused
    from kernel.checks import store as cstore

    key, made = _tests_key(project), False
    try:
        if key is None:
            cstore.enable(project, "tests", person=person, persona=persona, config={"source": SOURCE}, every="1d")
            key, made = "tests", True
        else:
            entry = cstore.enabled(project)[key]
            cfg = dict(entry.get("config") or {})
            if not str(cfg.get("command") or "").strip() and cfg.get("source") != SOURCE:
                cstore.enable(project, key, person=person, persona=persona, config={**cfg, "source": SOURCE},
                              every=entry.get("every"), on_fail=list(entry.get("on_fail") or []))
    except (DecisionRefused, ValueError) as exc:
        if key is None:
            return {"check": None, "verdict": None, "enabled_now": False,
                    "said": f"Health did not take it: no tests check is on and {exc}"}
    entry = cstore.enabled(project)[key]
    row = cstore.record(project, key, entry, as_result(project, run), person=person, persona=persona, via="import",
                        machine=run.get("machine") or None)
    said = (f"Health: {row['verdict']} (imported from {provenance(run)['machine']})"
            + ("; the tests check was turned on to read imported results" if made else ""))
    return {"check": key, "verdict": row["verdict"], "enabled_now": made, "said": said,
            "href": f"#/p/{project.pid}/checks?explain={key}"}


def elsewhere(project: Any) -> bool:
    """Whether the project's runner record says its tests run on another machine."""
    from kernel import runner_record

    try:
        return bool(runner_record.chosen(project, runs="elsewhere"))
    except (OSError, ValueError, KeyError):
        return False


__all__ = ["SOURCE", "STALE_DAYS", "after_import", "as_result", "elsewhere", "latest", "provenance"]
