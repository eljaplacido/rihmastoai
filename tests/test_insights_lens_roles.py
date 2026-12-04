"""The product owner, operations and compliance read their own lens (FR-INS2-AC-9, M-194/M-011): eight lenses, each
question answered from the records with impact, rows and an action, not measured said with why and never 0, and each
card asked in its own words answered by Ask Rihma by rule."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assistant, insights_capacity_chat, insights_chat, insights_lens, scorecard  # noqa: E402

ROLES = ("product_owner", "operations", "compliance")


class RolesTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)
        self.plain = fx.plain(self)

    def test_FR_INS2_AC_9_eight_lenses_and_the_three_roles_read_their_own(self):
        self.assertEqual(len(insights_lens.LENSES), 8)
        for persona in ROLES:
            self.assertEqual(insights_lens.lens_of(persona), persona)
            for project in (None, self.game, self.plain):
                m = insights_lens.lens(self.factory, persona, project)
                self.assertEqual(m["lens"], persona)
                self.assertTrue(3 <= len(m["questions"]) <= 5)
                for q in m["questions"]:
                    self.assertIn(q["state"], scorecard.STATES, q)
                    self.assertNotIn("Could not be read", q["answer"], (persona, q["id"]))
                    self.assertTrue(q["answer"].strip())
                    for r in q["rows"]:
                        self.assertTrue(r["href"] and r["href"].startswith("#/"), (persona, q["id"], r))
        self.assertEqual(insights_lens.lens_of("stakeholder"), "business_owner")
        self.assertIn("converge", insights_lens.LENSES["ai_architect"]["asks"])

    def test_FR_INS2_AC_9_not_measured_is_said_never_zero(self):
        for persona in ROLES:
            for q in insights_lens.lens(self.factory, persona, self.plain)["questions"]:
                if q["state"] == "not_measured":
                    self.assertNotRegex(q["answer"], r"(^|\s)0(%| of)", (persona, q["id"]))

    def test_FR_INS2_AC_9_each_card_in_its_own_words_is_answered_by_rule(self):
        for persona in ROLES:
            for q in insights_lens.lens(self.factory, persona, self.game)["questions"]:
                if q["id"] == "needle":
                    continue
                self.assertEqual(insights_chat.card_of(q["question"]), q["id"], q["question"])
                got = insights_capacity_chat.answer(self.factory, q["question"], self.game, persona)
                if q["id"] in insights_capacity_chat.ROLE_CARDS:
                    self.assertEqual(got["by"], "rule")
                    self.assertTrue(got["answer"].strip())
        got = assistant.ask(self.factory, "What runs live, and is any of it down?", persona="operations",
                            project_id=self.game.pid)
        self.assertEqual(got["by"], "rule")

    def test_FR_INS2_AC_9_what_does_operations_or_compliance_see_answers_by_rule(self):
        for role in ("operations", "compliance"):
            got = assistant.ask(self.factory, f"what does {role} see?", persona="developer")
            self.assertEqual(got["by"], "rule", (role, got))
            self.assertEqual(got["matches"], ["insights_lens"], (role, got))
            self.assertIn(f"lens={role}", got["navigate"]["route"], (role, got))


if __name__ == "__main__":
    unittest.main()
