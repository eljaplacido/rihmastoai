"""Rows for the shared route and command tables (tests/test_brief_ln.py, tests/test_access.py): what a project should
have in an area, set for every project and for one, Undo, and a person's confirmation of the kind of problem
(FR-RDY1-AC-4, FR-CYN1). Each is signed by the person the table names.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """PUT and POST rows on the built project, each signed by a named person."""
    b = w["built"].pid
    return [
        ("put_readiness_expectations", "PUT", "/api/readiness/expectations",
         lambda who, got: {"area": "docs", "level": "strict", "reason": "every project documents its owners",
                           "person": who, "persona": "developer"}),
        ("put_project_readiness_expectations", "PUT", f"/api/projects/{b}/readiness/expectations",
         lambda who, got: {"area": "tests", "level": "strict", "reason": "the loans service is customer facing",
                           "person": who, "persona": "developer"}),
        ("post_readiness_undo", "POST", "/api/readiness/expectations/undo",
         lambda who, got: {"project": b, "person": who, "persona": "developer"}),
        ("post_cynefin_confirm", "POST", f"/api/projects/{b}/cynefin/confirm",
         lambda who, got: {"domain": "complicated", "note": "an expert can answer what is open", "person": who,
                           "persona": "developer"}),
    ]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """Each signed `rihmasto readiness|cynefin` command; the access test refuses every one before it acts."""
    who = ["--person", "Mallory Example", "--persona", "developer"]
    return {
        "readiness expect": ["readiness", "expect", "docs", "strict", "--project", pid, "--reason", "owners named",
                             *who],
        "readiness undo": ["readiness", "undo", "--project", pid, *who],
        "cynefin confirm": ["cynefin", "confirm", pid, "complex", *who],
    }


__all__ = ["cli_writes", "write_rows"]
