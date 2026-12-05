"""The signed writes of wave 3's automations and fixes (FR-FIX1, FR-AUM1) for the write-route inventories
(tests/test_brief_ln.py, tests/test_access.py): a suggestion dismissed everywhere, and a project joining a group of
related projects and dismissing one."""

from __future__ import annotations

from typing import Any

from kernel import fixes

AREA = "test-dismiss"
TAG = "loans-suite"


def dismissable(pids: list[str]) -> fixes.Fix:
    """A fix a person may dismiss: its dismissal sets a harmless tag (set_tags, PUT /api/projects/{pid}/tags)."""
    return fixes.Fix(id="test-dismiss.tags", area=AREA, kind="tags", title="Tag the project again", op="set_tags",
                     projects=pids, args={p: {"tags": ["not-now"]} for p in pids}, priority="P3", cause="dismissable",
                     dismiss="set_tags", evidence={"said": "a test suggestion", "count": len(pids)})


def _shared(w: dict[str, Any]) -> None:
    """Two projects share a tag, so they are a group of related projects (kernel/project_groups.py)."""
    for p in (w["built"], w["asking"]):
        tags = [t for t in p.meta.get("tags") or [] if t != TAG]
        p.update_meta(tags=[*tags, TAG])


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b, a = w["built"].pid, w["asking"].pid
    fixes.register(AREA, lambda factory, project: [dismissable([b])])
    case.addCleanup(fixes.unregister, AREA)

    def joined(got: dict[str, Any]) -> str:
        _shared(w)
        return f"/api/projects/{b}/groups/join"
    return [
        ("post_fixes_dismiss", "POST", "/api/fixes/dismiss",
         lambda who, got: {"fixes": ["test-dismiss.tags"], "person": who, "persona": "developer"}),
        ("post_project_group_join", "POST", joined,
         lambda who, got: {"group": TAG, "person": who, "persona": "developer"}),
        ("post_project_group_dismiss", "POST", f"/api/projects/{a}/groups/dismiss",
         lambda who, got: {"group": TAG, "person": who, "persona": "developer"}),
    ]
