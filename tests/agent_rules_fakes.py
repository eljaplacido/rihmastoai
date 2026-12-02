"""The agent context area's signed write for the write-route inventories (tests/test_brief_ln.py, tests/test_access.py):
Rihmasto records the rules the coding agents read on an adopted project (FR-AGR1)."""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """POST .../agent-rules/record on the Data tests' adopted project (a small local repository)."""
    import data_fixture

    pid = data_fixture.adopted(case).pid
    return [("post_agent_rules_record", "POST", f"/api/projects/{pid}/agent-rules/record",
             lambda who, got: {"person": who, "persona": "developer"})]
