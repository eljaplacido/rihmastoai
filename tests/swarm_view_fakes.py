"""The swarm view's signed writes for tests/test_brief_ln.py's write coverage (FR-SWV1-AC-5): a standing rule on a
project and platform-wide, each taken away again, and a snooze of a Needs you item."""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    return [
        ("post_swarm_rule", "POST", f"/api/projects/{b}/swarm/rules",
         lambda who, got: {"kind": "failing", "match": "any", "days": 7, "person": who, "persona": "developer"}),
        ("post_swarm_rule_remove", "POST", f"/api/projects/{b}/swarm/rules/remove",
         lambda who, got: {"rule": got["post_swarm_rule"]["rule"]["id"], "person": who, "persona": "developer"}),
        ("post_swarm_rule_platform", "POST", "/api/swarm/rules",
         lambda who, got: {"kind": "context_high", "threshold": 90, "person": who, "persona": "developer"}),
        ("post_swarm_rule_platform_remove", "POST", "/api/swarm/rules/remove",
         lambda who, got: {"rule": got["post_swarm_rule_platform"]["rule"]["id"], "person": who,
                           "persona": "developer"}),
        ("post_swarm_attention", "POST", f"/api/projects/{b}/swarm/attention",
         lambda who, got: {"action": "snooze", "items": ["claude-code:none"], "hours": 2, "person": who,
                           "persona": "developer"}),
    ]
