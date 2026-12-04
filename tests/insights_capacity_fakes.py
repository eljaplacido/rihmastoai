"""Fixtures for this build group's signed writes (FR-INS2-AC-10, FR-F1, FR-QTA1, CO-7): generic projects only.

- ``write_rows(case, w)``: the signed writes for tests/test_brief_ln.py's inventory: a play-test issue on the built
  project (the whole build), capacity set to applied for it, and a shared quota in a folder under the test's own;
- ``cli_writes(pid, tmp)``: the signed ``rihmasto insights causes-resolve`` for tests/test_access.py.
"""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    shared = str(case.tmp / "shared-quota")
    return [
        ("post_playtest_issue", "POST", f"/api/projects/{b}/playtest/issue",
         lambda who, got: {"subsystem": "*", "text": "the save button does nothing", "person": who,
                           "persona": "end_user"}),
        ("post_capacity_mode", "POST", "/api/capacity/mode",
         lambda who, got: {"mode": "applied", "project": b, "person": who, "persona": "it"}),
        ("post_capacity_quota", "POST", "/api/capacity/quota",
         lambda who, got: {"resource": "gpu-box", "slots": 2, "shared": shared, "person": who, "persona": "it"}),
    ]


def cli_writes(pid: str, tmp: Any) -> dict[str, list[str]]:
    who = ["--person", "Mallory Example"]
    return {"insights": ["insights", "causes-resolve", "cause.ci_failing", "--note", "fixed upstream", *who,
                         "--persona", "operations"]}


__all__ = ["cli_writes", "write_rows"]
