"""Health's fixture for the write-route inventories (FR-HLT1; tests/test_brief_ln.py, tests/test_access.py): the built
project's secret scan kept one hit, so a person can mark it a fixture through POST
/api/projects/{pid}/checks/secrets/marks, signed."""

from __future__ import annotations

from typing import Any

HIT = {"file": "app/settings.py", "line": 3, "rule": "RT-SECRET-ENTROPY", "title": "High-entropy value",
       "evidence": "TOKEN = \"ab***\"", "where": "source", "verdict": "possibly real", "by": "rule",
       "reason": "no sign it is a fixture or a URL path: treat it as real until a person says otherwise",
       "line_mark": "0123456789abcdef0123"}


def keep_hit(project: Any) -> None:
    """One judged hit kept for the project, as the secret scan keeps them (kernel/checks/secret_hits.py)."""
    project.write("checks/hits/secrets.json", {"at": "2026-11-30T10:00:00Z", "hits": [dict(HIT)], "coverage": {}})


def secrets_on(project: Any) -> None:
    """The secret scan enabled on the project, as a developer turns it on (FR-HLT2's acts need it on)."""
    from kernel.checks import store as cstore

    if "secrets" not in cstore.enabled(project):
        cstore.enable(project, "secrets", person="Builder Example", persona="developer")


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The signed writes of Health's block: the built project's one hit marked a fixture by a developer; then
    (FR-HLT2) a path left out of the secret scan and read again, a folder left out, the CI check's repository named
    (no run: nothing reaches GitHub) and the secret scan run again as one job, waited for."""
    keep_hit(w["built"])
    secrets_on(w["built"])
    b = w["built"].pid
    dev = lambda **more: (lambda who, got: {**more, "person": who, "persona": "developer"})   # noqa: E731
    return [("post_check_secret_marks", "POST", f"/api/projects/{b}/checks/secrets/marks",
             lambda who, got: {"files": [HIT["file"]], "verdict": "fixture", "reason": "a demo value",
                               "person": who, "persona": "developer"}),
            ("post_secret_exclude", "POST", f"/api/projects/{b}/checks/secrets/excludes",
             dev(path="tests/fixtures", why="made-up keys for the tests")),
            ("post_secret_exclude_revoke", "POST", f"/api/projects/{b}/checks/secrets/excludes/revoke",
             dev(path="tests/fixtures", why="the fixtures are read again")),
            ("post_check_exclude", "POST", f"/api/projects/{b}/checks/secrets/exclude",
             dev(folder="vendor", reason="third-party code, scanned upstream")),
            ("post_check_repo", "POST", f"/api/projects/{b}/checks/ci/repo", dev(repo="example/shop", run=False)),
            ("post_checks_run", "POST", "/api/checks/run", dev(pairs=[[b, "secrets"]], wait=True))]
