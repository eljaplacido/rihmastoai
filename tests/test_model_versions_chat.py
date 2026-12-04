"""Ask Rihma about a project's model versions (FR-MLO1, FR-MLO3), by rule from the register.

The eval gate is read before anything is proposed; a promotion, rollback, measurement, registration or drift check
is the signed operation the Model versions view sends, offered only to a persona whose act it is. Nothing is written
before Confirm."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from smc_fakes import PERSON, in_production, record  # noqa: E402
from test_choices_chat import acts  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import model_versions as mv  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class ModelChat(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Churn model")

    def ask(self, words, persona="developer"):
        return ask(self.factory, words, persona=persona, project_id=self.p.pid, person=PERSON)

    def confirm(self, proposal, persona="developer"):
        call = proposal["args"]["call"]
        status, body, _ = self.call(call["method"], call["path"], {**call["body"], "person": PERSON,
                                                                   "persona": persona})
        self.assertIn(status, (200, 201), body)
        return body

    def test_FR_MLO1_AC_5_which_model_version_runs_answers_and_offers_the_next_promotion_by_rule(self):
        answer = self.ask("which model version runs?")
        self.assertIn("no model version registered", answer["answer"])
        self.assertEqual(answer["navigate"]["route"], f"#/p/{self.p.pid}/model_versions")
        mv.register(self.p, record(0.9), person=PERSON, persona="developer")
        answer = self.ask("which model version runs?")
        made = acts(answer)
        self.assertEqual([(m["args"]["op"], m["args"]["to"]) for m in made], [("promote_model_version", "staging")])
        before = len(self.p.ledger().records())
        self.confirm(made[0])
        self.assertEqual(mv.get(self.factory.project(self.p.pid), 1)["stage"], "staging")
        self.assertGreater(len(self.p.ledger().records()), before)
        answer = self.ask("mikä malliversio on tuotannossa", persona="developer")
        self.assertEqual(acts(answer), [])
        self.assertIn("product owner", answer["answer"])                         # production is not a developer's

    def test_FR_MLO1_AC_5_a_promotion_reads_the_gate_first_and_says_why_not(self):
        mv.register(self.p, record(0.7, threshold=0.8), person=PERSON, persona="developer")
        answer = self.ask("promote model version 1 to staging")
        self.assertEqual(acts(answer), [])
        self.assertIn("does not meet its threshold", answer["answer"])
        answer = self.ask("promote model version 1 to production")
        self.assertIn("one step at a time", answer["answer"])
        mv.register(self.p, record(0.9), person=PERSON, persona="developer")
        made = acts(self.ask("promote model version 2 to staging because the new data is in"))
        self.assertEqual(made[0]["args"]["call"]["body"]["reason"], "the new data is in")

    def test_FR_MLO1_AC_5_roll_back_the_model_and_record_an_eval_are_proposed_to_who_may(self):
        self.assertIn("nothing to roll back", self.ask("roll back the model")["answer"])
        in_production(self.p, 2)
        answer = self.ask("roll back the model", persona="compliance")
        self.assertEqual(acts(answer), [])
        made = acts(self.ask("palauta edellinen malli", persona="operations"))
        self.assertEqual([m["args"]["op"] for m in made], ["rollback_model_version"])
        self.confirm(made[0], persona="operations")
        self.assertEqual(mv.in_production(self.factory.project(self.p.pid))["version"], 1)
        made = acts(self.ask("record eval 0.91 for model version 1", persona="operations"))
        self.assertEqual(made[0]["args"]["call"]["body"]["value"], 0.91)

    def test_FR_MLO1_AC_5_a_pasted_run_record_is_checked_before_it_is_offered(self):
        bad = record()
        bad["datasets"][0]["card"].pop("licence")
        answer = self.ask("register this run record: " + json.dumps(bad))
        self.assertEqual(acts(answer), [])
        self.assertIn("licence", answer["answer"])
        made = acts(self.ask("register this run record: " + json.dumps(record())))
        self.assertEqual([m["args"]["op"] for m in made], ["register_model_version"])
        self.confirm(made[0])
        self.assertEqual(len(mv.versions(self.factory.project(self.p.pid))), 1)

    def test_FR_MLO3_AC_3_is_the_model_drifting_answers_by_rule_and_offers_the_retrain_proposal(self):
        self.assertIn("not measured", self.ask("is the model drifting?")["answer"])
        in_production(self.p, 1)
        mv.measure(self.p, 1, 0.6, person=PERSON, persona="developer")
        answer = self.ask("is the model drifting?")
        made = acts(answer)
        self.assertEqual([m["args"]["op"] for m in made], ["check_model_drift"])
        self.assertIn("fell to 0.6", answer["answer"])
        body = self.confirm(made[0])
        self.assertTrue(body["card"])
        again = self.ask("ajautuuko malli")
        self.assertEqual(acts(again), [])
        self.assertIn(body["card"], again["answer"])                              # it waits in the Inbox


if __name__ == "__main__":
    unittest.main()
