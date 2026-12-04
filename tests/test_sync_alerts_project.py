"""Sync alerts per project (FR-SAL1): inside a project only its alerts, the same as the bell's GET there; Ask Rihma
proposes Investigate now (signed, confirmed) and says when a project looks calm and when it was read; asking to set
up an alert is not answered here."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_cockpit import CockpitTestCase  # noqa: E402
from test_sync_alerts import Alerts, alert  # noqa: E402

from kernel import kept_answers, sync_alerts, sync_alerts_chat  # noqa: E402


class ProjectScopeTest(Alerts):
    def setUp(self) -> None:
        super().setUp()
        self.shop, self.blog = self.new(title="Shop"), self.new(title="Blog")
        self.give(self.shop, alert(self.shop, "critical", "deploy", blocking=True),
                  alert(self.shop, "warning", "ide_sync"))
        self.give(self.blog, alert(self.blog, "warning", "hitl"))

    def test_FR_SAL1_AC_5_inside_a_project_only_its_alerts(self) -> None:
        got = sync_alerts.grouped(self.factory, self.shop)
        self.assertEqual([g["project"] for g in got["projects"]], [self.shop.pid])
        out = sync_alerts_chat.answer(self.factory, "what are my alerts?", self.shop, "operations")
        self.assertTrue(out["answer"].startswith("Shop: "))
        self.assertNotIn("Blog", out["answer"])
        self.assertIn("Read ", out["answer"])
        self.assertEqual(out["by"], "rule")

    def test_FR_SAL1_AC_6_investigate_now_is_proposed_signed(self) -> None:
        out = sync_alerts_chat.answer(self.factory, "is Shop in sync?", None, "developer")
        prop = out["propose"][0]
        self.assertEqual(prop["args"]["op"], "investigate_sync")
        self.assertEqual(prop["project"], self.shop.pid)
        self.assertEqual(prop["args"]["call"]["path"], f"/api/projects/{self.shop.pid}/investigate/sync")
        self.assertEqual(prop["args"]["control"], "sync_alerts_investigate")
        deploy = sync_alerts_chat.answer(self.factory, "is production behind?", self.shop, "operations")
        self.assertEqual([s["do"] for s in deploy["steps"]], [f"{self.shop.pid}:deploy"])

    def test_FR_SAL1_AC_7_calm_says_when_it_was_read_and_writes_are_not_answered(self) -> None:
        calm = self.new(title="Quiet")
        out = sync_alerts_chat.answer(self.factory, "is Quiet in sync?", None, "developer")
        self.assertIn("Quiet looks synced and calm", out["answer"])
        self.assertIn("(read ", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{calm.pid}/overview")
        self.assertIsNone(sync_alerts_chat.answer(self.factory, "set up alerts for failing checks", None, "it"))
        self.assertIsNone(sync_alerts_chat.answer(self.factory, "[UI focus · Sync alert] explain", None, "it"))


class RouteTest(CockpitTestCase):
    def test_FR_SAL1_AC_8_the_bell_get_and_ask_read_the_same_alerts(self) -> None:
        kept_answers.forget_all()
        self.addCleanup(kept_answers.forget_all)
        shop, blog = self.new(title="Shop"), self.new(title="Blog")
        by = {shop.pid: [alert(shop, "critical", "ci_cd", blocking=True)], blog.pid: [alert(blog, "warning", "hitl")]}
        with mock.patch("kernel.agent_drift._project_alerts", side_effect=lambda p: by.get(p.pid, [])):
            status, body, _ = self.call("GET", f"/api/projects/{shop.pid}/investigate/sync")
            self.assertEqual(status, 200, body)
            said = sync_alerts.grouped(self.factory, shop)
            all_status, everything, _ = self.call("GET", "/api/investigate/sync")
        self.assertEqual({a["project"] for a in body["alerts"]}, {shop.pid})
        self.assertEqual([a["title"] for a in body["alerts"]], [a["title"] for g in said["projects"]
                                                                for a in g["alerts"]])
        self.assertEqual(all_status, 200)
        self.assertEqual(set(everything["by_project"]), {shop.pid, blog.pid})


if __name__ == "__main__":
    unittest.main()
