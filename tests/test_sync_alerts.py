"""Sync alerts grouped per project (FR-SAL1, FB-0004): worst first, then by count, then by title; one kind kept by
its words; every project with alerts counted before the list is cut to its first 30; Ask Rihma names a project's
alerts by its title."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assistant_chain, kept_answers, sync_alerts, sync_alerts_chat  # noqa: E402


def alert(p, severity: str, category: str, n: int = 0, *, blocking: bool = False) -> dict:
    title = p.meta.get("title") or p.pid
    return {"severity": severity, "project": p.pid, "project_title": title, "category": category,
            "blocking": blocking, "personas": ["developer"], "title": f"{category} {n} in {title}",
            "detail": f"detail {n}", "route": f"#/p/{p.pid}/checks",
            "ask_prompt": f"[UI focus · Sync alert] Explain {category} {n} in {title}."}


class Alerts(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        kept_answers.forget_all()
        self.addCleanup(kept_answers.forget_all)
        self.by: dict[str, list[dict]] = {}
        patcher = mock.patch("kernel.agent_drift._project_alerts", side_effect=lambda p: self.by.get(p.pid, []))
        patcher.start()
        self.addCleanup(patcher.stop)

    def give(self, p, *alerts: dict) -> None:
        self.by[p.pid] = list(alerts)


class GroupedTest(Alerts):
    def test_FR_SAL1_AC_1_grouped_worst_first_then_count_then_title(self) -> None:
        a, b, c = self.new(title="Alpha"), self.new(title="Beta"), self.new(title="Gamma")
        self.give(a, alert(a, "warning", "ide_sync"))
        self.give(b, alert(b, "warning", "ide_sync", 1), alert(b, "warning", "hitl", 2))
        self.give(c, alert(c, "critical", "ci_cd", blocking=True))
        got = sync_alerts.grouped(self.factory)
        self.assertEqual([g["title"] for g in got["projects"]], ["Gamma", "Beta", "Alpha"])
        self.assertEqual([g["count"] for g in got["projects"]], [1, 2, 1])
        self.assertEqual(got["projects"][0]["worst"], "critical")
        self.assertEqual(got["categories"], {"ide_sync": 2, "hitl": 1, "ci_cd": 1})

    def test_FR_SAL1_AC_2_one_kind_is_kept_by_its_words(self) -> None:
        a = self.new(title="Alpha")
        self.give(a, alert(a, "warning", "ide_sync"), alert(a, "critical", "ci_cd"), alert(a, "warning", "deploy"))
        self.assertEqual(sync_alerts.category_of("show only CI alerts"), "ci_cd")
        self.assertEqual(sync_alerts.category_of("people in the loop alerts"), "hitl")
        self.assertEqual(sync_alerts.category_of("which env is behind"), "deploy_drift")
        self.assertIsNone(sync_alerts.category_of("anything new?"))
        got = sync_alerts.grouped(self.factory, category="ci_cd")
        self.assertEqual([x["category"] for g in got["projects"] for x in g["alerts"]], ["ci_cd"])
        self.assertEqual(sync_alerts.control_of({"category": "ci_cd"}), "health_run")
        self.assertEqual(sync_alerts.control_of({"category": "deploy", "control": "destinations_check"}),
                         "destinations_check")

    def test_FR_SAL1_AC_3_every_project_counted_past_the_first_thirty(self) -> None:
        projects = [self.new(title=f"Project {i:02d}") for i in range(12)]
        for p in projects:
            self.give(p, *[alert(p, "warning", "ide_sync", n) for n in range(3)])
        crit = projects[-1]
        self.give(crit, alert(crit, "critical", "ci_cd", blocking=True))
        got = sync_alerts.grouped(self.factory)
        self.assertEqual(sum(len(g["alerts"]) for g in got["projects"]), 30, "the list is cut to 30")
        self.assertEqual(len(got["by_project"]), 12, "yet every project with alerts is in by_project")
        self.assertEqual(got["by_project"][crit.pid]["worst"], "critical")
        self.assertEqual(sum(r["count"] for r in got["by_project"].values()), 34)
        self.assertEqual(len(got["projects"]), 12, "a project past the cut is still a group")
        self.assertEqual(got["projects"][0]["project"], crit.pid, "the critical one first")
        self.assertEqual({g["project"]: g["count"] for g in got["projects"]},
                         {pid: r["count"] for pid, r in got["by_project"].items()}, "each group counted over all")
        cut = [g for g in got["projects"] if len(g["alerts"]) < g["count"]]
        self.assertTrue(cut and all(g["count"] == 3 for g in cut), "a project past the cut keeps its own count")
        out = sync_alerts_chat.answer(self.factory, "what are my sync alerts?", None, "developer")
        self.assertEqual(sorted(out["sync_alerts"]["projects"]), sorted(p.pid for p in projects))
        self.assertEqual(out["sync_alerts"]["alerts"], 34)
        self.assertIn("Project 11: 1 alert(s), the worst critical", out["answer"])
        self.assertIn("And 6 more project(s) with alerts", out["answer"])

    def test_FR_SAL1_AC_4_ask_names_a_project_by_its_title(self) -> None:
        shop, blog = self.new(title="Shop"), self.new(title="Blog")
        self.give(shop, alert(shop, "critical", "ci_cd", blocking=True))
        self.give(blog, alert(blog, "warning", "hitl"))
        out = assistant_chain.first(self.factory, "alerts for Shop", None, "developer", None)
        self.assertEqual(out["matches"], ["sync_alerts"])
        self.assertEqual(out["sync_alerts"]["projects"], [shop.pid])
        self.assertIn("ci_cd 0 in Shop", out["answer"])
        self.assertNotIn("Blog", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{shop.pid}/checks", "control": "health_run"})
        self.assertEqual(out["followups"], ["Explain ci_cd 0 in Shop."])
        across = sync_alerts_chat.answer(self.factory, "which project has the most alerts?", None, "developer")
        self.assertEqual(across["sync_alerts"]["projects"], [shop.pid, blog.pid])
        self.assertIn("Shop: 1 alert(s), the worst critical", across["answer"])


if __name__ == "__main__":
    unittest.main()
