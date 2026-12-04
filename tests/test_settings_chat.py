"""A project's maturity, mode and title from Ask Rihma in a person's own words, English or Finnish (FR-SCH1).

The settings preview is read before anything is offered and its impact is said; the proposal is the signed
change_settings the Project settings dialog sends. Nothing is written before Confirm."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_choices_chat import ChoicesChat, acts  # noqa: E402  (its ask, confirm and project)

from kernel import settings_chat  # noqa: E402


class SettingsChat(ChoicesChat):
    def test_FR_SCH1_AC_1_make_a_project_production_maturity_names_it_says_the_impact_and_confirm_sets_it(self):
        other = self.new(title="Stock sync")
        before = len(other.ledger().records())
        answer = self.ask("make Stock sync production maturity because customers use it", project=self.p)
        made = acts(answer)
        self.assertEqual([m["args"]["op"] for m in made], ["change_settings"])
        self.assertIn("Stock sync: maturity demo to production", answer["answer"])
        self.assertIn("preview", answer)
        self.assertEqual(made[0]["args"]["call"]["path"], f"/api/projects/{other.pid}/settings")
        self.assertEqual(made[0]["args"]["call"]["body"]["reason"], "customers use it")
        self.assertEqual(len(other.ledger().records()), before, "nothing is written before Confirm")
        self.confirm(made[0])
        self.assertEqual(self.factory.project(other.pid).meta["maturity"], "production")
        answer = self.ask("make nonexistent thing pilot maturity")
        self.assertIn("I do not know which project", answer["answer"])

    def test_FR_SCH1_AC_2_finnish_words_set_the_maturity_and_the_mode(self):
        self.assertEqual(settings_chat.asked("aseta kypsyydeksi tuotanto"), ({"maturity": "production"}, ""))
        self.assertEqual(settings_chat.asked("vaihda kypsyystaso pilotiksi")[0], {"maturity": "pilot"})
        self.assertEqual(settings_chat.asked("vaihda tila sokraattiseksi")[0], {"mode": "socratic"})
        self.assertIsNone(settings_chat.asked("mikä on projektin tila?"))
        made = acts(self.ask("vaihda kypsyystaso pilotiksi koska tiimi kokeilee"))
        self.assertEqual(made[0]["args"]["call"]["body"]["maturity"], "pilot")
        self.assertEqual(made[0]["args"]["call"]["body"]["reason"], "tiimi kokeilee")

    def test_FR_SCH1_AC_3_rename_the_project_is_proposed_signed_and_a_persona_that_may_not_is_told_who_may(self):
        answer = self.ask('rename the project to "Tool library"')
        made = acts(answer)
        self.assertEqual(made[0]["args"]["call"]["body"]["title"], "Tool library")
        self.confirm(made[0])
        self.assertEqual(self.factory.project(self.p.pid).meta["title"], "Tool library")
        again = self.ask("call this project Tool library")
        self.assertEqual(acts(again), [])
        self.assertIn("nothing to change", again["answer"])
        refused = self.ask("rename the project to Something else", persona="it")
        self.assertEqual(acts(refused), [])
        self.assertIn("may not change what was set", refused["answer"])

    def test_FR_SCH1_AC_3_loosening_a_posture_is_not_proposed_to_a_persona_that_may_not_loosen_it(self):
        p = self.new(maturity="pilot", title="Loans desk")
        self.confirm(acts(self.ask("use the balanced posture because this is a pilot", project=p))[0])
        denied = self.ask("make it demo maturity because testing", persona="developer", project=p)
        self.assertEqual(acts(denied), [])
        self.assertIn("business owner", denied["answer"])
        self.assertIn("compliance", denied["answer"])
        allowed = self.ask("make it demo maturity because testing", persona="business_owner", project=p)
        made = acts(allowed)
        self.assertEqual([m["args"]["op"] for m in made], ["change_settings"])
        self.confirm(made[0], persona="business_owner")
        self.assertEqual(self.factory.project(p.pid).meta["maturity"], "demo")


if __name__ == "__main__":
    unittest.main()
