"""The alerts bell in solo mode and per persona (kernel/agent_drift.py investigate_sync, FR-HITL2).

Solo (one person holds every persona), the bell counts only what blocks work: a failing check, an ask of a required
family or one put to a person outside. Everything else is still listed, under Also worth a look. Each alert names
the personas it is for, so the person's own are marked and shown first.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_drift, hitl  # noqa: E402

CI = {"count": 1, "detected": [{"provider": "GitHub Actions"}]}


class SoloBellTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Example shop")
        quiet = {"measured": True, "branch": "main", "work": {"total": 0}, "areas": []}
        for target, value in (("kernel.agent_drift._safe_wip", quiet), ("kernel.mycelium.ci_pipelines", CI)):
            patcher = mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_FR_HITL2_AC_10_solo_bell_counts_only_what_blocks_and_marks_the_persona_own(self) -> None:
        hitl.ask(self.p, text="Is the copy on the landing page right?", kind="question", family="general",
                 to_persona="product_owner", person="Aino Example", persona="developer")
        got = agent_drift.investigate_sync(self.factory, self.p, solo=True, persona="product_owner")
        cats = sorted(a["category"] for a in got["alerts"])
        self.assertEqual(cats, ["ci_cd", "hitl"])                 # still listed, worth a look
        self.assertEqual((got["alert_count"], got["blocking_count"]), (0, 0))
        self.assertTrue(all(a["blocking"] is False for a in got["alerts"]))
        mine = {a["category"]: a["mine"] for a in got["alerts"]}
        self.assertEqual(mine, {"ci_cd": False, "hitl": True})   # the ask is put to the product owner
        self.assertEqual(got["alerts"][0]["category"], "hitl")    # the person's own first
        team = agent_drift.investigate_sync(self.factory, self.p, solo=False)
        self.assertEqual((team["alert_count"], team["blocking_count"]), (2, 0))

        with mock.patch("kernel.checks.store.enabled", return_value=["unit"]), \
                mock.patch("kernel.checks.store.results", return_value=[{"verdict": "failed"}]):
            got = agent_drift.investigate_sync(self.factory, self.p, solo=True, persona="developer")
        failing = [a for a in got["alerts"] if a["category"] == "ci_cd"]
        self.assertEqual((got["alert_count"], got["blocking_count"]), (1, 1))
        self.assertTrue(failing[0]["blocking"] and failing[0]["mine"])
        self.assertIn("operations", failing[0]["personas"])

    def test_FR_HITL2_AC_10_the_bell_reads_the_blocking_count_solo_and_lists_the_rest(self) -> None:
        js = (ROOT / "cockpit" / "static" / "alerts_bell.js").read_text(encoding="utf-8")
        self.assertIn("solo ? data.blocking_count : data.alert_count", js)   # team mode counts every alert
        for words in ("Also worth a look", "For you", "Blocks work"):
            self.assertIn(words, js)

    def test_FR_HITL2_AC_10_a_required_family_ask_blocks_in_solo_mode(self) -> None:
        hitl.set_level(self.p, "legal", "require", person="Aino Example", persona="compliance")
        hitl.ask(self.p, text="May we keep the order history for five years?", kind="decision", family="legal",
                 options=["Yes", "No"], to_persona="compliance", person="Aino Example", persona="developer")
        got = agent_drift.investigate_sync(self.factory, self.p, solo=True, persona="it")
        asks = [a for a in got["alerts"] if a["category"] == "hitl"]
        self.assertEqual(len(asks), 1)
        self.assertTrue(asks[0]["blocking"])
        self.assertEqual(asks[0]["personas"], ["compliance"])
        self.assertFalse(asks[0]["mine"])
        self.assertEqual((got["alert_count"], got["blocking_count"]), (1, 1))

    def test_FR_HITL2_AC_10_the_kept_alerts_carry_no_persona(self) -> None:
        hitl.ask(self.p, text="Which colour?", kind="question", family="general", to_persona="product_owner",
                 person="Aino Example", persona="developer")
        agent_drift.investigate_sync(self.factory, self.p, fresh=False, solo=True, persona="product_owner")
        again = agent_drift.investigate_sync(self.factory, self.p, fresh=False, solo=True, persona="it")
        self.assertFalse(any(a["mine"] for a in again["alerts"] if a["category"] == "hitl"))


if __name__ == "__main__":
    unittest.main()
