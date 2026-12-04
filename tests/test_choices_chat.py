"""FR-CHG1-AC-14 and FR-POS6-AC-4: the choices made when a project starts stay changeable in Ask Rihma, by rule.

kernel/choices_chat.py reads a posture, its weights, the required topics, the maturity and the mode from plain words,
answers with what the change does now and later, and proposes the signed operation the cockpit's own dialog sends
(PUT /posture, PUT /settings). Nothing is written until the person confirms; a persona the route refuses is told
who may; a change that loosens needs a reason. No model is called."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import posture as kposture  # noqa: E402
from kernel.assistant import ask  # noqa: E402

PERSON = "Aino Example"


def acts(answer):
    return [p for p in answer.get("propose") or [] if p.get("action") == "act"]


class ChoicesChat(CockpitTestCase):
    def ask(self, words, persona="product_owner", project=None):
        return ask(self.factory, words, persona=persona, project_id=(project or self.p).pid, person=PERSON)

    def setUp(self):
        super().setUp()
        self.p = self.new()

    def confirm(self, proposal, persona="product_owner"):
        call = proposal["args"]["call"]
        status, body, _ = self.call(call["method"], call["path"], {**call["body"], "person": PERSON,
                                                                   "persona": persona})
        self.assertIn(status, (200, 201), body)
        return body


class SettingsTest(ChoicesChat):
    def test_FR_CHG1_AC_14_ask_rihma_changes_the_maturity_with_its_preview_and_confirm_lands_signed(self):
        before = len(self.p.ledger().records())
        answer = self.ask("set maturity to pilot because the team is trying it")
        made = acts(answer)
        self.assertEqual([m["args"]["op"] for m in made], ["change_settings"])
        self.assertIn("maturity demo to pilot", answer["answer"])
        self.assertEqual(len(self.p.ledger().records()), before, "nothing is written before Confirm")
        self.assertEqual(made[0]["args"]["call"]["body"]["reason"], "the team is trying it")
        self.confirm(made[0])
        self.assertEqual(self.factory.project(self.p.pid).meta["maturity"], "pilot")
        signed = [r["event"]["payload"] for r in self.p.ledger().records()[before:]]
        self.assertTrue(any(pl.get("person") == PERSON and pl.get("persona") == "product_owner" for pl in signed))

    def test_FR_CHG1_AC_14_the_mode_changes_too_and_the_same_value_is_said_as_nothing_to_change(self):
        made = acts(self.ask("switch the mode to socratic"))
        self.assertEqual(made[0]["args"]["call"]["body"].get("mode"), "socratic")
        answer = self.ask("set maturity to demo")
        self.assertEqual(acts(answer), [])
        self.assertIn("nothing to change", answer["answer"])

    def test_FR_CHG1_AC_14_a_persona_that_may_not_is_told_who_may(self):
        answer = self.ask("set maturity to pilot", persona="it")
        self.assertEqual(acts(answer), [])
        self.assertIn("An IT may not change what was set", answer["answer"])
        self.assertIn("product owner", answer["answer"])

    def test_FR_CHG1_AC_14_a_question_is_answered_not_proposed(self):
        self.assertEqual(acts(self.ask("can I set maturity to pilot?")), [])


class PostureTest(ChoicesChat):
    def test_FR_POS6_AC_4_ask_rihma_proposes_a_posture_with_what_it_does_and_confirm_sets_it(self):
        answer = self.ask("use the regulated posture because audits are coming")
        made = acts(answer)
        self.assertEqual([m["args"]["op"] for m in made], ["set_posture"])
        self.assertIn("to regulated", answer["answer"])
        self.assertIn("What it does", answer["answer"])
        self.assertIn("preview", answer)
        self.assertIsNone(kposture.record_of(self.factory.project(self.p.pid)), "nothing written before Confirm")
        self.confirm(made[0])
        rec = kposture.record_of(self.factory.project(self.p.pid))
        self.assertEqual(rec["name"], "regulated")
        again = self.ask("use the regulated posture")
        self.assertEqual(acts(again), [])
        self.assertIn("nothing to change", again["answer"])

    def test_FR_POS6_AC_4_weights_and_required_topics_are_read_from_words(self):
        made = acts(self.ask("weight security 3"))
        self.assertEqual(made[0]["args"]["weights"]["security"], 3)
        made = acts(self.ask("require accessibility"))
        self.assertGreaterEqual(made[0]["args"]["weights"]["ux"], 2, "accessibility is required at ux 2 or more")

    def test_FR_POS6_AC_4_a_loosening_change_needs_a_reason_and_a_persona_that_may_loosen(self):
        self.confirm(acts(self.ask("use the regulated posture because audits are coming"))[0])
        answer = self.ask("use the prototype posture")
        self.assertEqual(acts(answer), [])
        self.assertIn("loosens", answer["answer"])
        answer = self.ask("use the prototype posture", persona="developer")
        self.assertEqual(acts(answer), [])
        self.assertIn("may not choose a posture", answer["answer"])

    def test_FR_POS6_AC_4_a_posture_is_proposed_only_when_the_words_say_posture(self):
        for words in ("go to production", "move to production", "make it production ready", "choose production",
                      "set production"):
            with self.subTest(words=words):
                self.assertNotIn("set_posture", [m["args"]["op"] for m in acts(self.ask(words))])
        for words in ("switch to the production posture", "set the posture to production",
                      "change the posture to production"):
            with self.subTest(words=words):
                made = acts(self.ask(words))
                self.assertEqual([(m["args"]["op"], m["args"]["posture"]) for m in made],
                                 [("set_posture", "production")])

    def test_FR_POS6_AC_4_as_is_not_a_reason_so_a_loosening_still_asks_for_one(self):
        self.confirm(acts(self.ask("use the regulated posture because audits are coming"))[0])
        answer = self.ask("use the prototype posture as a test")
        self.assertEqual(acts(answer), [])
        self.assertIn("loosens", answer["answer"])
        made = acts(self.ask("use the prototype posture since this is a spike", persona="business_owner"))
        self.assertEqual(made[0]["args"]["reason"], "this is a spike")

    def test_FR_POS6_AC_4_a_question_about_gnomon_goes_to_gnomons_posture(self):
        answer = self.ask("use the regulated posture in gnomon")
        self.assertNotEqual([m["args"]["op"] for m in acts(answer)], ["set_posture"])


if __name__ == "__main__":
    unittest.main()
