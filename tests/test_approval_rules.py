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

    def test_FR_APL1_AC_2_look_alike_letters_do_not_hide_a_critical_or_an_outward_action(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light")
        for action in ("gіt puѕh -f origin maіn", "rм -rf /", "ｇｉｔ ｐｕｓｈ origin x",
                       "git pu​sh origin x"):
            held = action_gate.request_approval(self.p, agent="claude-code", action=action, risk="low",
                                                target="docs/a.md", operator="Elja")
            self.assertEqual(held["state"], "pending", action.encode("unicode_escape"))

    def test_FR_APL1_AC_2_light_holds_a_deploy_or_publish_and_still_approves_routine_local_work(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light")
        for action in ("deploy the service to staging", "npm publish", "git push origin feature",
                       "twine upload dist/*", "helm upgrade web ./chart", "release v1.2 to the store",
                       "kubectl rollout restart deploy/web", "docker push registry.example/web:1.2"):
            held = action_gate.request_approval(self.p, agent="claude-code", action=action, risk="low",
                                                target="src/app.py", operator="Elja")
            self.assertEqual((held["state"], held["risk"]), ("pending", "high"), action)
            self.assertTrue(held["outward"], action)
            self.assertIn("deploy or publish always waits for a person", held["why"])
        local = action_gate.request_approval(self.p, agent="claude-code", action="rm -r build/ and rebuild",
                                             risk="low", target="src/app.py", operator="Elja")
        self.assertEqual((local["state"], local["risk"]), ("approved", "high"))
        self.assertFalse(local.get("outward"))
        notes = action_gate.request_approval(self.p, agent="claude-code", action="edit the notes", risk="low",
                                             target="docs/release-notes.md", operator="Elja")
        self.assertEqual(notes["state"], "approved")        # a release in the target's name is still local work
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light", agents=["release-bot"])
        named = action_gate.request_approval(self.p, agent="release-bot", action="npm publish", risk="low",
                                             target="src/app.py", operator="Elja")
        self.assertEqual(named["state"], "approved")        # a rule that names its agent is the person's explicit act
        from kernel import hitl_chat
        out = hitl_chat.answer(self.factory, "light standing rule please", self.p, "developer")
        self.assertIn("deploy and publish still wait", out["answer"])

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


class ReviewFindingsTest(FactoryTestCase):
    """What the independent review of FR-APL1 found, each held."""

    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Reviewed")

    def ask(self, action: str, risk: str = "low", target: str = "src/app.py", agent: str = "claude-code") -> dict:
        return action_gate.request_approval(self.p, agent=agent, action=action, risk=risk, target=target,
                                            operator="Elja")

    def test_FR_APL1_AC_9_the_kernel_reads_the_risk_an_agent_declares_as_a_floor(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="light")
        dropped = self.ask("drop the production database", risk="low")
        self.assertEqual((dropped["state"], dropped["risk"], dropped["declared_risk"]), ("pending", "critical", "low"))
        self.assertIn("judged critical", dropped["risk_floor"])
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced")
        self.assertEqual(self.ask("kubectl apply -f k8s/", risk="low")["state"], "pending")     # judged high
        self.assertEqual(self.ask("npm run build", risk="low")["state"], "approved")

    def test_FR_APL1_AC_9_ids_stay_unique_past_the_kept_window_and_a_poll_reads_its_own_action(self):
        made = [self.ask(f"step {i}")["id"] for i in range(action_gate.MAX_ITEMS + 5)]
        self.assertEqual(len(set(made)), len(made))
        critical = self.ask("terraform destroy", risk="critical")
        self.assertEqual(action_gate.get(self.p, critical["id"])["state"], "pending")

    def test_FR_APL1_AC_9_the_daily_cap_holds_however_many_asks_come(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced", daily_cap=3)
        for i in range(action_gate.MAX_ITEMS + 10):
            self.ask(f"step {i}")
        self.assertEqual(kinds(self.p).count("action_auto_approved"), 3)

    def test_FR_APL1_AC_9_every_rule_ends_and_bad_numbers_are_refused_not_crashed(self):
        state = approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced")
        self.assertTrue(state["rule"]["until"])                   # 30 days unless said, never open-ended
        for bad in ({"days": 0}, {"days": 91}, {"days": "x"}, {"daily_cap": float("inf")}, {"daily_cap": 0},
                    {"daily_cap": 1001}):
            with self.assertRaises(ValueError, msg=bad):
                approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced", **bad)

    def test_FR_APL1_AC_9_rule_ids_keep_counting_across_strict(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced")
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="strict")
        again = approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced")
        self.assertEqual(again["rule"]["id"], "AR-2")

    def test_FR_APL1_AC_9_a_target_pattern_stays_inside_its_folder(self):
        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced", targets=["docs/*"])
        self.assertEqual(self.ask("edit", target="docs/a.md")["state"], "approved")
        self.assertEqual(self.ask("edit", target="docs/../deploy/prod.yaml")["state"], "pending")
        self.assertEqual(self.ask("edit", target="docs/sub/b.md")["state"], "pending")

    def test_FR_APL1_AC_9_a_rule_stops_when_its_author_may_no_longer_act(self):
        from unittest import mock

        approval_rules.set_rules(self.p, person="Elja", persona="developer", preset="balanced")
        with mock.patch("kernel.access.require", side_effect=DecisionRefused("grant removed")):
            held = self.ask("npm test")
        self.assertEqual(held["state"], "pending")
        self.assertIn("may no longer act", held["why"])


class ChatReviewTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Chat review")
        for r in ("low", "low", "medium"):
            action_gate.request_approval(self.p, agent="agy", action="npm run build", risk=r, operator="Elja")

    def ask(self, question: str):
        from kernel import hitl_chat
        return hitl_chat.answer(self.factory, question, self.p, "developer")

    def test_FR_APL1_AC_10_stop_auto_approval_proposes_strict(self):
        self.assertEqual(self.ask("stop auto-approval please")["propose"][0]["args"]["preset"], "strict")

    def test_FR_APL1_AC_10_except_leaves_out_what_it_names(self):
        out = self.ask("approve all agent actions except ACT-0002")
        self.assertEqual(out["propose"][0]["args"]["ids"], ["ACT-0001", "ACT-0003"])
        out = self.ask("approve pending actions except medium")
        self.assertEqual(out["propose"][0]["args"]["ids"], ["ACT-0001", "ACT-0002"])

    def test_FR_APL1_AC_10_other_questions_are_not_taken_for_agent_actions(self):
        for q in ("approve the plan", "use the light theme", "what actions should I take today?"):
            out = self.ask(q)
            self.assertFalse(out and any(p["args"].get("op") in ("actions_decide_batch", "approval_rules")
                                         for p in out.get("propose", [])), q)


if __name__ == "__main__":
    unittest.main()
