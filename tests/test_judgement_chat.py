"""Producer, judges and decider per decision (FR-JDG1, M-011): each open card says who produced it, which viewpoints
judged it and which are missing, and who decides; solo needs no approvals; Ask Rihma answers rubber-stamping, missing
viewpoints and who decided by rule, and proposes an endorsement only to a persona who judges from that viewpoint."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import judgement_chat, judgement_roles, quorum, teams  # noqa: E402
from kernel.canon import Canon  # noqa: E402

AINO = "Aino Example"


class JudgementTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.shop = self.new(title="Shop")
        self.card = Canon(self.shop).card("approval", "Rotate the webhook token and change the auth flow",
                                          body="the oauth token for the public webhook")

    def test_FR_JDG1_AC_1_producer_judges_and_decider_of_a_card(self):
        got = judgement_roles.pjd(self.shop, self.card["id"])
        self.assertEqual(got["card"], self.card["id"])
        self.assertIn("security", got["judges"]["missing"])
        self.assertIn("Producer:", got["line"])
        self.assertIn("Decider:", got["line"])
        quorum.endorse(self.shop, self.card["id"], person=AINO, persona="it", lens="security", verdict="approve")
        again = judgement_roles.pjd(self.shop, self.card["id"])
        self.assertNotIn("security", again["judges"]["missing"])
        self.assertEqual(len(again["judges"]["endorsements"]), 1)
        self.assertEqual([c["card"] for c in judgement_roles.open_pjd(self.shop)], [self.card["id"]])

    def test_FR_JDG1_AC_2_solo_says_no_approval_is_needed(self):
        with mock.patch.object(teams, "is_solo", return_value=True):
            got = judgement_roles.pjd(self.shop, self.card["id"])
        self.assertTrue(got["solo"])
        self.assertIn(judgement_roles.SOLO, got["line"])

    def test_FR_JDG1_AC_3_ask_rihma_on_rubber_stamping_and_missing_viewpoints(self):
        got = judgement_chat.answer(self.factory, "are we rubber-stamping decisions?", None, "compliance")
        self.assertEqual(got["by"], "rule")
        self.assertEqual(got["matches"], ["judgement"])
        self.assertIn(self.card["id"], got["answer"])
        who = judgement_chat.answer(self.factory, f"who decided {self.card['id']}?", self.shop, "developer")
        self.assertIn("Producer:", who["answer"])
        self.assertIsNone(judgement_chat.answer(self.factory, "what is the weather", None, "it"))

    def test_FR_JDG1_AC_4_an_endorsement_is_proposed_only_to_who_judges_from_it(self):
        mine = judgement_chat.answer(self.factory, f"invite security to {self.card['id']}", self.shop, "it")
        acts = [p for p in mine["propose"] if p.get("action") == "act"]
        self.assertEqual(acts[0]["args"]["op"], "endorse_card")
        self.assertEqual(acts[0]["args"]["call"]["path"],
                         f"/api/projects/{self.shop.pid}/cards/{self.card['id']}/endorse")
        self.assertEqual(acts[0]["args"]["call"]["body"]["lens"], "security")
        theirs = judgement_chat.answer(self.factory, f"invite security to {self.card['id']}", self.shop, "end_user")
        self.assertFalse([p for p in theirs["propose"] if p.get("action") == "act"])
        self.assertIn("is for it or compliance", theirs["answer"])


if __name__ == "__main__":
    unittest.main()
