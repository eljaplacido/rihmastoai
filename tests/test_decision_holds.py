"""A decision held until its quorum is met (M-013, FR-QRM1): approving a change, enforcement, road or deploy-gate card
needs the project's distinct approvals, never by the person who opened it when separation of duties is on, and every
touched viewpoint when that is asked; reject and defer are never held; working alone the quorum steps aside; a batch
says each held card. Ask Rihma says why and proposes the endorsement or the quorum, signed. Invented cards only.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import decide_apply, decision_holds, governance_holds_chat, quorum, triage  # noqa: E402
from kernel.canon import Canon, DecisionRefused  # noqa: E402

OWNER = {"person": "Aino Example", "persona": "business_owner"}
PO = {"person": "Pekka Example", "persona": "product_owner"}


class Holds(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Loans")
        self.canon = Canon(self.p)
        self.cid = self.canon.card("change", "Show overdue loans first", payload={"person": "Sanna Example"})["id"]
        team = mock.patch("kernel.teams.is_solo", return_value=False)      # a team: the quorum acts
        team.start()
        self.addCleanup(team.stop)

    def test_FR_QRM1_AC_1_an_approve_short_of_the_quorum_is_held_and_says_what_it_needs(self):
        quorum.set_policy(self.p, required_approvals=2, **OWNER)
        with self.assertRaises(DecisionRefused) as e:
            self.canon.decide(self.cid, "accept", **PO)
        self.assertIn("held by the project's quorum", str(e.exception))
        self.assertIn("needs 1 more approval", str(e.exception))
        quorum.endorse(self.p, self.cid, person="Mia Example", persona="developer", lens="security")
        self.assertEqual(self.canon.decide(self.cid, "accept", **PO)["verdict"], "accept")

    def test_FR_QRM1_AC_2_reject_and_defer_are_never_held(self):
        quorum.set_policy(self.p, required_approvals=3, **OWNER)
        self.assertEqual(self.canon.decide(self.cid, "reject", reason="not now", **PO)["verdict"], "reject")

    def test_FR_QRM1_AC_3_the_person_who_opened_it_does_not_decide_it_with_separation_of_duties(self):
        quorum.set_policy(self.p, required_approvals=1, no_self_approval=True, **OWNER)
        st = decision_holds.status(self.p, self.canon.get_card(self.cid), "Sanna Example")
        self.assertTrue(st["held"] and st["self"])
        with self.assertRaises(DecisionRefused) as e:
            self.canon.decide(self.cid, "accept", person="Sanna Example", persona="product_owner")
        self.assertIn("another person decides it", str(e.exception))
        self.assertFalse(decision_holds.status(self.p, self.canon.get_card(self.cid), "Pekka Example")["held"])

    def test_FR_QRM1_AC_4_working_alone_the_quorum_steps_aside_and_says_so(self):
        with mock.patch("kernel.teams.is_solo", return_value=True):
            saved = quorum.set_policy(self.p, required_approvals=2, **OWNER)
            self.assertIn("steps aside", saved["steps_aside"])
            self.assertEqual(self.canon.decide(self.cid, "accept", **PO)["verdict"], "accept")

    def test_FR_QRM1_AC_5_ask_rihma_says_why_it_is_held_and_proposes_the_endorsement_and_the_quorum(self):
        quorum.set_policy(self.p, required_approvals=2, **OWNER)
        a = governance_holds_chat.answer(self.factory, f"why is {self.cid} held", self.p, "product_owner",
                                         "Pekka Example")
        self.assertIn("needs 1 more approval", a["answer"])
        self.assertEqual(a["propose"][0]["args"]["op"], "endorse_card")
        why_not = governance_holds_chat.answer(self.factory, f"why can't I approve {self.cid}?", self.p,
                                               "product_owner", "Pekka Example")
        self.assertIn("needs 1 more approval", why_not["answer"])
        q = governance_holds_chat.answer(self.factory, "set the quorum to 3", self.p, "business_owner")
        self.assertEqual((q["propose"][0]["args"]["op"], q["propose"][0]["args"]["required_approvals"]),
                         ("set_quorum", 3))
        self.assertEqual(quorum.policy(self.p)["required_approvals"], 2)        # proposed, nothing written
        # Non-card IDs (tasks, automations) must not be stolen by governance_holds_chat.
        for q in ("why is T-001 blocked?", "what does AU-3 need?", "endorse T-001 from security"):
            self.assertIsNone(governance_holds_chat.answer(self.factory, q, self.p, "developer", "Pekka Example"), q)

    def test_FR_QRM1_AC_5_a_batch_reports_each_held_card_and_goes_on(self):
        quorum.set_policy(self.p, required_approvals=2, **OWNER)
        ready = self.canon.card("change", "Email a reminder", payload={"person": "Sanna Example"})["id"]
        quorum.endorse(self.p, ready, person="Mia Example", persona="developer", lens="security")
        q = self.canon.add_question("Use ISO dates?", "business", blocking=False)
        self.canon.add_opinion(q["id"], "business", "Yes, ISO 8601")
        qcard = self.canon.ask(q["id"])["id"]
        real_apply = triage._apply

        def apply_with_accept(canon, row, person, persona):
            if row["kind"] == "change":
                canon.decide(row["card"], "accept", person=person, persona=persona, reason="batch accept")
            else:
                real_apply(canon, row, person, persona)

        with mock.patch.object(triage, "_apply", side_effect=apply_with_accept):
            out = decide_apply.apply(self.factory, person=PO["person"], persona=PO["persona"],
                                     sign=lambda pid, decs: PO["persona"], project=self.p.pid)
        self.assertEqual([x["ref"] for x in out["left"]], [self.cid], out)
        self.assertIn("held by the project's quorum", out["left"][0]["why"])
        self.assertEqual({x["ref"] for x in out["applied"]}, {ready, qcard}, out)
        self.assertEqual(self.canon.get_card(self.cid)["state"], "open")
        self.assertEqual(self.canon.get_card(ready)["state"], "decided")
        self.assertEqual(self.canon.get_card(qcard)["state"], "decided")


if __name__ == "__main__":
    import unittest

    unittest.main()
