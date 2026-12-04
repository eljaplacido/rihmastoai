"""Sync alerts in Ask Rihma's chain (FR-SAL1): "is it in sync with origin?" stays the upstream answer (FR-RPJ1), a
coding agent's, the board's or a vault's sync is not an alert question, and recording an alert is a write the
alerts answer never takes; a project named by its title is still answered with its alerts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_sync_alerts import Alerts, alert  # noqa: E402

from kernel import assistant_chain, sync_alerts_chat  # noqa: E402

NOT_ALERTS = ("is this project in sync with upstream?", "is my coding agent in sync?", "is Claude Code in sync with Shop?",
              "is the board in sync with the plan?", "is my vault in sync", "record an alert in Shop: checkout is slow",
              "log a monitoring alert on checkout", "raise an alert for Shop", "report an alert on checkout",
              "is my cursor agent in sync with origin?")


class RoutingTest(Alerts):
    def setUp(self) -> None:
        super().setUp()
        self.shop = self.new(title="Shop")
        self.shop.update_meta(source_kind="adopted")
        self.shop.write("adopted.json", {"source": "/src/shop", "source_kind": "folder",
                                         "last_sync": {"at": "2026-12-01T10:00:00Z", "new_commits": 2}})
        self.give(self.shop, alert(self.shop, "critical", "deploy", blocking=True))

    def test_FR_SAL1_AC_9_upstream_agent_and_write_questions_are_not_taken(self) -> None:
        for asked in ("is it in sync with origin?", "is it in sync?"):
            out = assistant_chain.first(self.factory, asked, self.shop, "developer", None)
            self.assertEqual(out["matches"], ["data_sync"], asked)
            self.assertIn("Last look upstream", out["answer"])
        for asked in NOT_ALERTS:
            self.assertFalse(sync_alerts_chat.asks(asked), asked)
            self.assertIsNone(sync_alerts_chat.answer(self.factory, asked, self.shop, "developer"), asked)
            got = assistant_chain.first(self.factory, asked, self.shop, "developer", None) or {}
            self.assertNotEqual(got.get("matches"), ["sync_alerts"], asked)
        self.assertIsNone(sync_alerts_chat.answer(self.factory, "is Nowhere in sync?", None, "developer"),
                          "a name that is no project is not answered with alerts")
        named = assistant_chain.first(self.factory, "is Shop in sync?", None, "developer", None)
        self.assertEqual(named["matches"], ["sync_alerts"])
        self.assertEqual(named["sync_alerts"]["projects"], [self.shop.pid])


if __name__ == "__main__":
    unittest.main()
