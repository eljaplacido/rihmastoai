"""The first notification channel's signed writes (FR-NOT1), for the write-route tables of tests/test_brief_ln.py
and tests/test_access.py: IT adds a Teams channel by its variable's name, tests it (the variable is not set here, so
nothing is sent and the test says not configured), and switches the automations that log square signals (none here:
the switch is recorded with nothing switched)."""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [("post_notify_channel", "POST", "/api/notify/channels",
             lambda who, got: {"sink": "teams", "url_env": "RIHMA_TEST_TEAMS_URL_UNSET", "person": who,
                               "persona": "it"}),
            ("post_notify_channel_test", "POST",
             lambda got: f"/api/notify/channels/{got['post_notify_channel']['channel']['id']}/test",
             lambda who, got: {"person": who, "persona": "it"}),
            ("post_notify_switch", "POST", "/api/notify/switch",
             lambda who, got: {"person": who, "persona": "it"})]
