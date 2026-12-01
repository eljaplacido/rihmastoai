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


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The signed write of Health's block: the built project's one hit marked a fixture by a developer."""
    keep_hit(w["built"])
    b = w["built"].pid
    return [("post_check_secret_marks", "POST", f"/api/projects/{b}/checks/secrets/marks",
             lambda who, got: {"files": [HIT["file"]], "verdict": "fixture", "reason": "a demo value",
                               "person": who, "persona": "developer"})]
