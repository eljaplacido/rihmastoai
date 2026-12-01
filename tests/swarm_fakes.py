"""The agent swarm's signed writes (FR-SWM1) for the write-route inventories (tests/test_brief_ln.py,
tests/test_access.py): nudge a coding agent on the built project, then withdraw that nudge, each by a named person."""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    return [("post_swarm_nudge", "POST", f"/api/projects/{b}/swarm/nudge",
             lambda who, got: {"to": "claude-code", "text": f"What is left on T-001? ({who})", "person": who,
                               "persona": "developer"}),
            ("post_swarm_withdraw", "POST", f"/api/projects/{b}/swarm/withdraw",
             lambda who, got: {"nudge": (got.get("post_swarm_nudge") or {}).get("nudge", {}).get("id", "N-0001"),
                               "person": who, "persona": "developer"})]
