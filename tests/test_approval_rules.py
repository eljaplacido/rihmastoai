"""FR-APL1: approval fatigue. A person's standing rule approves routine agent actions at once in their name, never a
critical one, within its agents, targets, daily cap and end date; several actions are decided in one batch (never a
critical approval); and the approval load warns, with what would ease it, without throttling anything."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import action_gate, approval_rules  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402


def kinds(project) -> list[str]:
    return [r["event"]["kind"] for r in project.ledger().records()]


class StandingRuleTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Side project")

    def ask(self, risk: str, agent: str = "claude-code", target: str = "src/app.py") -> dict:
        return action_gate.request_approval(self.p, agent=agent, action=f"do a {risk} thing", risk=risk,
                                            target=target, operator="Elja")

    def test_FR_APL1_AC_1_no_rule_is_strict_and_every_action_waits(self):
        self.assertEqual(approval_rules.rules(self.p)["preset"], "strict")
        r = self.ask("low")
        self.assertEqual(r["state"], "pending")
        self.assertIn("no standing rule", r["why"])

    def test_FR_APL1_AC_2_balanced_approves_low_risk_in_the_persons_name_and_holds_the_rest(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced", reason="routine")
        low, medium, critical = self.ask("low"), self.ask("medium"), self.ask("critical")
        self.assertEqual(low["state"], "approved")
        self.assertEqual((low["decision"]["person"], low["decision"]["rule"]), ("Elja", "AR-1"))
        self.assertEqual(medium["state"], "pending")
        self.assertEqual(critical["state"], "pending")
        self.assertIn("approval_rules_set", kinds(self.p))
        self.assertEqual(kinds(self.p).count("action_auto_approved"), 1)

    def test_FR_APL1_AC_2_light_still_never_approves_a_critical_action(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light")
        self.assertEqual(self.ask("high")["state"], "approved")
        self.assertEqual(self.ask("critical")["state"], "pending")
        with self.assertRaisesRegex(ValueError, "never approved by a rule"):
            approval_rules.set_rules(self.p, person="Elja", persona="developer", max_risk="critical")

    def test_FR_APL1_AC_3_agents_targets_and_the_daily_cap_bound_the_rule(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", max_risk="medium",
                                 agents=["claude-code"], targets=["src/*"], daily_cap=2)
        self.assertEqual(self.ask("low", agent="codex")["state"], "pending")
        self.assertEqual(self.ask("low", target="deploy/prod.yaml")["state"], "pending")
        self.assertEqual(self.ask("low")["state"], "approved")
        self.assertEqual(self.ask("medium")["state"], "approved")
        third = self.ask("low")
        self.assertEqual(third["state"], "pending")
        self.assertIn("reached its 2 approvals", third["why"])

    def test_FR_APL1_AC_4_a_rule_is_a_persons_act_and_strict_ends_it(self):
        with self.assertRaises(DecisionRefused):
            approval_rules.set_rules(self.p, person="factory", persona="developer", preset="light")
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light")
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="strict", reason="audit week")
        self.assertEqual(self.ask("low")["state"], "pending")


class BatchTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Batch")
        self.ids = [action_gate.request_approval(self.p, agent="agy", action=f"step {i}", risk=r, operator="Elja")["id"]
                    for i, r in enumerate(("low", "medium", "critical"))]

    def test_FR_APL1_AC_5_a_batch_approves_each_and_holds_a_critical_one(self):
        out = action_gate.decide_many(self.p, self.ids + ["ACT-9999"], verdict="approve", person="Elja",
                                      persona="developer")
        self.assertEqual([d["id"] for d in out["decided"]], self.ids[:2])
        self.assertEqual({s["id"] for s in out["skipped"]}, {self.ids[2], "ACT-9999"})
        self.assertEqual(action_gate.get(self.p, self.ids[2])["state"], "pending")
        self.assertEqual(kinds(self.p).count("action_approval_decided"), 2)
        self.assertEqual(kinds(self.p).count("action_approvals_batch"), 1)

    def test_FR_APL1_AC_5_a_batch_may_reject_a_critical_one_and_never_edits(self):
        out = action_gate.decide_many(self.p, self.ids, verdict="reject", person="Elja", persona="developer")
        self.assertEqual(len(out["decided"]), 3)
        with self.assertRaisesRegex(ValueError, "one action at a time"):
            action_gate.decide_many(self.p, self.ids, verdict="edit", person="Elja", persona="developer")


class LoadTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Busy")

    def test_FR_APL1_AC_6_the_load_warns_and_suggests_but_never_throttles(self):
        calm = approval_rules.load(self.p)
        self.assertFalse(calm["warning"])
        for i in range(approval_rules.QUEUE_WARN):
            action_gate.request_approval(self.p, agent="agy", action=f"step {i}", risk="low", operator="Elja")
        busy = approval_rules.load(self.p)
        self.assertTrue(busy["warning"])
        self.assertEqual(busy["pending"], approval_rules.QUEUE_WARN)
        self.assertEqual({a["kind"] for a in busy["advice"]} & {"batch", "preset"}, {"batch", "preset"})
        self.assertNotIn("throttle", str(busy).lower())


class ChatTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Chatty")
        for r in ("low", "low", "critical"):
            action_gate.request_approval(self.p, agent="agy", action=f"a {r} step", risk=r, operator="Elja")

    def ask(self, question: str) -> dict:
        from kernel import hitl_chat
        return hitl_chat.answer(self.factory, question, self.p, "developer")

    def test_FR_APL1_AC_7_ask_rihma_proposes_a_batch_without_the_critical_one(self):
        out = self.ask("approve all the low risk agent actions")
        args = out["propose"][0]["args"]
        self.assertEqual((args["op"], args["verdict"]), ("actions_decide_batch", "approve"))
        self.assertEqual(args["ids"], ["ACT-0001", "ACT-0002"])
        everything = self.ask("approve all pending actions")
        self.assertNotIn("ACT-0003", everything["propose"][0]["args"]["ids"])
        self.assertIn("critical", everything["answer"])

    def test_FR_APL1_AC_7_ask_rihma_proposes_a_standing_rule_and_answers_the_load(self):
        out = self.ask("auto-approve routine actions, balanced please")
        self.assertEqual(out["propose"][0]["args"]["preset"], "balanced")
        self.assertIn("critical action always waits", out["answer"])
        strict = self.ask("make agent actions strict again")
        self.assertEqual(strict["propose"][0]["args"]["preset"], "strict")
        self.assertIn("agent actions wait", self.ask("is there approval fatigue here?")["answer"])
        self.assertIsNone(self.ask("what is the weather"))


if __name__ == "__main__":
    unittest.main()
