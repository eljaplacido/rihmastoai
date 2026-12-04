"""Signed writes of the data, review, charts and walkthrough group, for the cockpit's write inventories
(tests/test_brief_ln.py, tests/test_access.py): a folder map read again and a store budget set, in the cockpit and
on the command line."""

from __future__ import annotations

from typing import Any

from data_fixture import adopted


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    pid = adopted(case).pid
    return [("post_data_material_reread", "POST", f"/api/projects/{pid}/data/material/reread",   # FR-DAT2-AC-1
             lambda who, got: {"person": who, "persona": "developer"}),
            ("put_data_budgets", "PUT", "/api/data/budgets",                                    # FR-DAT2-AC-5
             lambda who, got: {"bytes": "500 MB", "store": "jobs", "person": who, "persona": "it"})]


def cli_writes(pid: str, tmp: Any) -> dict[str, list[str]]:
    """`rihmasto data budget` and `rihmasto data reread`, signed (kernel/context_cli.py, FR-DAT2-AC-1, AC-5)."""
    who = ["--person", "Mallory Example"]
    return {"data budget": ["data", "budget", "--size", "500MB", "--store", "jobs", *who, "--persona", "it"],
            "data reread": ["data", "reread", pid, *who, "--persona", "developer"]}
