"""Ask Rihma about the portfolio (FR-PFL1): which project needs attention first, worst first with why, the stale ones,
and the next step from real state: scan the stale projects with one signature (apply_fixes, status.scan)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_portfolio import Portfolio  # noqa: E402

from kernel import assistant_chain, portfolio_chat  # noqa: E402


class PortfolioChatTest(Portfolio, FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.old, self.broken, self.calm = self.new(title="Old"), self.new(title="Broken"), self.new(title="Calm")
        self.scanned(self.old)
        self.factory.clock.advance(days=9)
        self.scanned(self.broken, daily=[1] * 14)
        self.scanned(self.calm)
        self.states = {self.broken.pid: "failing", self.calm.pid: "ok", self.old.pid: "ok"}

    def test_FR_PFL1_AC_6_which_project_needs_attention_first_worst_first_with_why(self) -> None:
        out = assistant_chain.first(self.factory, "which project needs attention first?", None, "business_owner",
                                    None)
        self.assertEqual(out["matches"], ["portfolio"])
        self.assertEqual(out["by"], "rule")
        self.assertEqual(out["portfolio"]["rows"], [self.broken.pid, self.old.pid, self.calm.pid])
        self.assertIn("1. Broken: failing (health)", out["answer"])
        self.assertIn("7 commits in 7 days", out["answer"])
        self.assertIn("2. Old: stale: scanned 9 days ago (over 7)", out["answer"])
        self.assertEqual(out["navigate"], {"route": "#/home", "control": "portfolio_widget"})
        self.assertEqual(out["steps"][0]["navigate"]["route"], f"#/p/{self.broken.pid}/overview")

    def test_FR_PFL1_AC_7_the_stale_ones_and_one_signed_scan_proposed(self) -> None:
        out = portfolio_chat.answer(self.factory, "which projects are stale?", None, "developer")
        self.assertEqual(out["portfolio"]["rows"], [self.old.pid])
        self.assertIn("Next: scan the 1 project(s)", out["answer"])
        prop = out["propose"][0]
        self.assertEqual(prop["args"]["op"], "apply_fixes")
        self.assertEqual(prop["args"]["fixes"], ["status.scan"])
        self.assertEqual(prop["args"]["projects"], [self.old.pid])
        self.assertEqual(prop["args"]["call"]["path"], "/api/fixes/apply")
        self.assertIsNone(portfolio_chat.answer(self.factory, "what is the weather", None, "developer"))

    def test_FR_PFL1_AC_9_stale_because_a_person_acted_is_scanned_too(self) -> None:
        self.factory.clock.advance(hours=2)
        self.calm.log("card_moved", {"card": "C-1", "person": "Dana Developer", "persona": "developer"})
        out = portfolio_chat.answer(self.factory, "which projects are stale?", None, "developer")
        self.assertEqual(out["portfolio"]["rows"], [self.calm.pid, self.old.pid])
        self.assertEqual(out["portfolio"]["acted"], [self.calm.pid])
        self.assertIn("Next: scan the 1 project(s) never scanned or over 7 days old", out["answer"])
        self.assertIn("and Calm, which a person acted on after its scan", out["answer"])
        ops = [(p["args"]["op"], p["args"].get("projects") or p["project"]) for p in out["propose"]]
        self.assertEqual(ops, [("apply_fixes", [self.old.pid]), ("scan_project", self.calm.pid)])
        self.assertEqual(out["propose"][1]["args"]["call"]["path"], f"/api/projects/{self.calm.pid}/scan")

    def test_FR_PFL1_AC_8_nothing_stale_says_so_and_proposes_nothing(self) -> None:
        self.scanned(self.old, n=2)
        out = portfolio_chat.answer(self.factory, "which projects are stale?", None, "developer")
        self.assertIn("No project is stale or never scanned", out["answer"])
        self.assertEqual(out["propose"], [])


if __name__ == "__main__":
    unittest.main()
