"""A stand-in area for fixes and batch apply (F2, FR-FIX1): a provider that suggests real, harmless cockpit
operations, so the apply route, Ask Rihma and the write-route inventories (tests/test_brief_ln.py, tests/test_access.py)
exercise the whole path without any area's own provider."""

from __future__ import annotations

from typing import Any

from kernel import fixes

AREA = "test-area"


def tags_fix(pids: list[str], *, fid: str = "test-area.tags", priority: str = "P2", cause: str = "",
             critical: bool = False, tag: str = "fixed-by-rihma") -> fixes.Fix:
    """A fix whose operation sets a project's tags (set_tags, PUT /api/projects/{pid}/tags)."""
    return fixes.Fix(id=fid, area=AREA, kind="tags", title="Tag the project", op="set_tags", projects=pids,
                     args={p: {"tags": [tag]} for p in pids}, priority=priority, cause=cause, critical=critical,
                     evidence={"said": f"{len(pids)} project(s) have no tag", "count": len(pids),
                               "href": "#/projects"},
                     writes={p: [f"projects/{p}/project.json (tags)"] for p in pids})


def provide(case: Any, made: list[fixes.Fix] | Any) -> None:
    """Register the stand-in area for this test only: ``made`` is a list of fixes, or a function of (factory,
    project) that returns them."""
    fixes.register(AREA, made if callable(made) else (lambda factory, project: list(made)))
    case.addCleanup(fixes.unregister, AREA)


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The signed write of the fixes block (POST /api/fixes/apply) for the write-route inventories: one fix on the
    built project, applied once by a named person."""
    provide(case, lambda factory, project: [tags_fix([w["built"].pid])])
    return [("post_fixes_apply", "POST", "/api/fixes/apply",
             lambda who, got: {"fixes": ["test-area.tags"], "person": who, "persona": "developer"})]
