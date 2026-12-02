"""The latest scheduled run of a project's Test suite check, said one way wherever its tests are said (sweep
SW-board-5).

Health showed "Test suite failed: 17 failed, 581 passed" from the scheduled check, while the developer briefing said
the tests were "not measured by Rihmasto yet" and Ask said the suite "could not run at the baseline". The
assessment's measure and the adoption's baseline are older pictures: once the project's own Test suite check
(kernel/checks/suite.py) has a measured verdict, that verdict, its counts and its time are what is said, and the
older baseline is named as older.
"""

from __future__ import annotations

import re
from typing import Any

_COUNT = re.compile(r"(\d+) (failed|passed|errors?)\b")


def latest(project: Any, after: Any = None) -> dict[str, Any] | None:
    """The newest Test suite result, when it has a measured verdict (passed or failed): verdict, counts said, time;
    with ``after``, only when it is newer than that time (a baseline taken later is the newer picture)."""
    from kernel.agentobs.feeds import _when
    from kernel.checks import store

    try:
        rows = store.results(project, "tests", limit=1)
    except (OSError, ValueError):
        return None
    row = rows[-1] if rows else None
    since, at = _when(after), _when((row or {}).get("at"))
    if not row or row.get("verdict") not in ("passed", "failed") or (since is not None and (at is None or at <= since)):
        return None
    if row["verdict"] == "failed" and _setup(row):      # no test ran (wrong folder, missing packages): not a failure
        return None
    line = next((str(ln) for ln in row.get("evidence") or [] if _COUNT.search(str(ln))), "")
    counts = ", ".join(f"{n} {w}" for n, w in _COUNT.findall(line))
    return {"verdict": row["verdict"], "at": row.get("at"), "counts": counts, "via": row.get("via")}


def _setup(row: dict[str, Any]) -> bool:
    """Whether a failed run's cause is a setup gap or judged noise (kernel/health_causes.py): Health says it as not
    measured, so no reader says it failed (FR-NXT1)."""
    from kernel.health_causes import of

    cause = of(str(row.get("cause") or ""))
    return cause is not None and cause.realness in ("setup", "noise")


def said(suite: dict[str, Any]) -> str:
    """'the latest scheduled Test suite run failed (17 failed, 581 passed) at 2026-11-30 19:21 UTC'."""
    how = "scheduled " if suite.get("via") == "schedule" else ""
    counts = f" ({suite['counts']})" if suite.get("counts") else ""
    at = str(suite.get("at") or "")[:16].replace("T", " ")
    return f"the latest {how}Test suite run {suite['verdict']}{counts}" + (f" at {at} UTC" if at else "")
