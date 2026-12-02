"""A check's incident follows the check's latest result (FR-HLT1 with FR-HEAL1).

One rule says whether a check's result is a failure someone must act on (``wants``): the result's cause, named by
Health's rules when the record carries none (records written before runs logged their cause are judged the same way
now). A setup gap or judged noise is no failure; nor is an infrastructure check with nothing to measure
(kernel/itops_heal.py ``swept``).

- ``settle``: after a check runs (kernel/checks/store.py), its open incident is closed when the new result is no
  failure: it passed, or people judged what it found not real, or it could only say what is missing (a setup gap)
  and the incident was never about a real failure. An incident of a real failure stays open while the check cannot
  measure: not measured is never passed. A run that still fails counts on the one open incident of that check
  (kernel/incidents.py), never opens a second.
- ``reconcile``: the ledger sweep (kernel/heal_wiring.py) closes every open check incident whose check's latest
  result is no failure by the same rule (incidents opened under an older rule among them), and keeps one open incident per check: an
  older one is closed as taken over by the newer.

Closing is by rule and recorded (``incident_closed``); nothing is learned from it, since no person acted.
"""

from __future__ import annotations

from typing import Any

BY = "a later run of the check"


def _cause(project: Any, row: dict[str, Any]) -> str | None:
    from kernel import health_causes

    if isinstance(row.get("cause"), str) and row["cause"]:
        return str(row["cause"])
    try:
        return health_causes.classify(project, row)
    except (AttributeError, LookupError, OSError, TypeError, ValueError):
        return None


def wants(project: Any, row: dict[str, Any]) -> bool:
    """Whether a check's result (a ``check_ran`` payload, or a kept result) is a failure that needs an incident."""
    from kernel.itops_heal import swept

    cause = _cause(project, row)
    return swept(row | ({"cause": cause} if cause else {}))


def _latest(project: Any, key: str) -> tuple[dict[str, Any] | None, str | None]:
    """A check's latest result and its cause as Health reads it now (people's marks on secret hits included)."""
    from kernel import health_causes
    from kernel.checks import store as cstore

    entry = cstore.enabled(project).get(key) or {"kind": key.split(":")[0]}
    row = health_causes.check_row(project, key, entry)
    last = row.get("last")
    if not last:
        return None, None
    return {"kind": row["kind"], "check": key, **last}, (row.get("cause") or {}).get("id")


def _closes(doc: dict[str, Any], row: dict[str, Any], cause: str | None) -> bool:
    """Whether a result that is no failure closes this incident: a pass or judged noise always; a setup gap only
    when the incident itself was not about a real failure (opened under the old rule, or a check that broke)."""
    from kernel import health_causes

    if _fixed(row, cause):
        return True
    was = health_causes.of(str(doc.get("cause") or "")) if doc.get("cause") else None
    return not (was is not None and was.realness in ("real", "look"))


def _fixed(row: dict[str, Any], cause: str | None) -> bool:
    """A pass, or hits people judged not real: the failure is gone (Insights' time to resolve counts it). A setup
    gap or a duplicate closed is no fix: the failure never was, or lives on in the newer incident."""
    from kernel import health_causes

    now = health_causes.of(cause)
    return row.get("verdict") == "passed" or (now is not None and now.realness == "noise")


def _why(row: dict[str, Any], cause: str | None) -> str:
    from kernel import health_causes

    c = health_causes.of(cause)
    said = f"{c.title} ({health_causes.REALNESS_WORDS[c.realness]})" if c else str(row.get("verdict"))
    return f"The check's run at {row.get('at')} is no failure: {said}. {str(row.get('summary') or '')[:200]}".strip()


def _open_of(factory: Any, pid: str | None, key: str | None = None) -> list[dict[str, Any]]:
    """The open check incidents, newest first: of one project (and one check), or of every live project."""
    from kernel import incidents as inc

    return [i for i in inc.incidents(factory, pid=pid, limit=100_000)
            if i["state"] not in inc.DONE and inc.per_check(str(i.get("kind")), str(i.get("where") or ""))
            and (key is None or i["where"] == f"check:{key}")]


def settle(project: Any, key: str, row: dict[str, Any]) -> list[str]:
    """Close the open incidents of a check whose new result is no failure; the ids closed."""
    from kernel import incidents as inc

    if project.pid.startswith("_") or wants(project, row):
        return []
    factory, cause = project.factory, _cause(project, row)
    note = _why(row, cause)
    return [inc.close_by_rule(factory, i["id"], by=BY, note=note, fixed=_fixed(row, cause))["id"]
            for i in _open_of(factory, project.pid, key) if _closes(i, row, cause)]


def _settle_project(factory: Any, project: Any, rows: list[dict[str, Any]]) -> list[str]:
    from kernel import incidents as inc

    closed: list[str] = []
    kept: dict[str, Any] = {}
    for i in rows:                                           # newest first: the first of a check stays
        key = str(i["where"]).removeprefix("check:")
        if key in kept:
            closed.append(inc.close_by_rule(factory, i["id"], by="a newer incident of the same check", fixed=False,
                                            note=f"{kept[key]} is the open incident of this check now")["id"])
            continue
        last, cause = _latest(project, key)
        if (last is not None and not wants(project, last | ({"cause": cause} if cause else {}))
                and _closes(i, last, cause)):
            closed.append(inc.close_by_rule(factory, i["id"], by=BY, note=_why(last, cause),
                                            fixed=_fixed(last, cause))["id"])
        else:
            kept[key] = i["id"]
    return closed


def _resay(factory: Any, doc: dict[str, Any]) -> None:
    """An open check incident opened under an older rule, said by today's classes: one opened as "failed" for
    values a person decides on says it needs a look (SW-health-1)."""
    from kernel import immune
    from kernel import incidents as inc

    msg = str(doc.get("message") or "")
    if immune.classify(doc)["id"] == "check_look" and msg.startswith("failed: "):
        msg = "needs a look: " + msg.removeprefix("failed: ")
    if msg != doc.get("message") or immune.classify(doc | {"message": msg})["id"] != doc.get("class"):
        inc.resay(factory, doc["id"], msg)


def reconcile(factory: Any) -> list[str]:
    """Every open check incident whose check no longer fails, or that a newer incident of the same check took over:
    closed; the ones left said by today's classes. An archived project's too: its setup-gap incidents close by the
    same rule as a live project's (SW-health-2). Returns the ids closed."""
    by: dict[str, list[dict[str, Any]]] = {}
    for i in _open_of(factory, None):            # the live projects' (one read); an archived one's by its id
        by.setdefault(str(i.get("project")), []).append(i)
    closed: list[str] = []
    for project in factory.projects(archived=True):
        if project.pid.startswith("_"):
            continue
        rows = _open_of(factory, project.pid) if project.meta.get("archived") else by.get(project.pid, [])
        if rows:
            closed += _settle_project(factory, project, rows)
            for i in rows:
                if i["id"] not in closed:
                    _resay(factory, i)
    return closed
