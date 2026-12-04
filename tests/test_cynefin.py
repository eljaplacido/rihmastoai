"""Cynefin as advice only, measured in shadow (FR-CYN1): a rule proposes clear, complicated, complex, chaotic or
disorder with its reasons and posture; reading writes nothing; a person confirms or changes it, signed and ledgered,
with no card and no gate; agreement is "not measured" until enough confirmations exist."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import cynefin  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon, DecisionRefused  # noqa: E402

BASE = {"questions": 0, "assumptions": 0, "adopted": False, "contract": False, "criteria": 0, "incidents": 0,
        "new_words": False, "known_words": False}


class ClassifyTest(FactoryTestCase):
    def test_FR_CYN1_AC_1_a_rule_proposes_a_domain_with_its_reasons_and_posture(self):
        self.assertEqual(cynefin.classify({**BASE, "incidents": 1})[0], "chaotic")
        self.assertEqual(cynefin.classify({**BASE, "new_words": True, "known_words": True})[0], "disorder")
        self.assertEqual(cynefin.classify({**BASE, "new_words": True})[0], "complex")
        self.assertEqual(cynefin.classify({**BASE, "adopted": True, "contract": True, "criteria": 4})[0], "clear")
        self.assertEqual(cynefin.classify({**BASE, "adopted": True, "questions": 3})[0], "complicated")
        p = self.new(title="Loans")
        before = len(p.ledger().records())
        v = cynefin.view(p)
        self.assertIn(v["proposed"]["domain"], cynefin.DOMAINS)
        self.assertTrue(v["proposed"]["reasons"])
        self.assertEqual(v["proposed"]["posture"], cynefin.POSTURE[v["proposed"]["domain"]])
        self.assertTrue(v["proposed"]["advisory"])
        self.assertEqual(len(p.ledger().records()), before)            # reading writes nothing

    def test_FR_CYN1_AC_2_a_person_confirms_signed_and_agreement_is_measured_only_when_enough(self):
        p = self.new(title="Loans")
        with self.assertRaises(DecisionRefused):
            cynefin.confirm(p, "complex", person="Aino Example", persona="stakeholder")
        with self.assertRaises(ValueError):
            cynefin.confirm(p, "simple", person="Aino Example", persona="developer")
        self.assertFalse(cynefin.agreement(self.factory)["measured"])   # nothing confirmed: not measured, never 0
        proposed = cynefin.propose(p)["domain"]
        other = next(d for d in cynefin.DOMAINS if d != proposed)
        for n in range(cynefin.ENOUGH):
            cynefin.confirm(p, proposed if n else other, person="Aino Example", persona="developer")
        rec = p.ledger().of_kind(cynefin.EVENT)[0]["event"]["payload"]
        self.assertEqual((rec["proposed"], rec["chosen"], rec["agreed"], rec["person"]),
                         (proposed, other, False, "Aino Example"))
        agree = cynefin.agreement(self.factory)
        self.assertTrue(agree["measured"])
        self.assertEqual((agree["agreed"], agree["confirmed"]), (cynefin.ENOUGH - 1, cynefin.ENOUGH))
        self.assertEqual(Canon(p).cards(), [])                           # no card asks for it: nothing waits

    def test_FR_CYN1_AC_3_ask_rihma_answers_and_offers_the_signed_confirmation(self):
        p = self.new(title="Loans")
        out = ask(self.factory, "What kind of problem is this?", persona="developer", project_id=p.pid)
        self.assertEqual((out["by"], out["matches"]), ("rule", ["cynefin_card"]))
        self.assertIn("Advice only", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "confirm_cynefin")
        self.assertEqual(out["navigate"]["control"], "cynefin_confirm")
        mark = ask(self.factory, "cynefin: mark it as chaotic", persona="developer", project_id=p.pid)
        self.assertEqual(mark["propose"][0]["args"]["domain"], "chaotic")
        direct = ask(self.factory, "confirm it as complex", persona="developer", project_id=p.pid)
        self.assertEqual((direct["by"], direct["matches"]), ("rule", ["cynefin_card"]))
        self.assertEqual(direct["propose"][0]["args"]["domain"], "complex")
        marked = ask(self.factory, "mark it as complex", persona="developer", project_id=p.pid)
        self.assertEqual(marked["propose"][0]["args"]["domain"], "complex")
        from kernel import cynefin_chat

        self.assertIsNone(cynefin_chat.answer(self.factory, "which domain is my app deployed to?", p, "developer"))
        non_conf = ask(self.factory, "What kind of problem is this?", persona="stakeholder", project_id=p.pid)
        self.assertEqual(non_conf["propose"], [])
        self.assertEqual(non_conf["navigate"]["control"], "cynefin_card")


class CynefinRoutesTest(CockpitTestCase):
    def test_FR_CYN1_AC_2_the_cockpit_reads_without_writing_and_signs_a_confirmation(self):
        p = self.new(title="Loans")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/cynefin")
        self.assertEqual((status, got["applies"]), (200, True))
        self.assertEqual(p.ledger().of_kind(cynefin.EVENT), [])
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/cynefin/confirm",
                                   {"domain": "complex", "person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["confirmed"]["chosen"], "complex")
        status, own, _ = self.call("GET", "/api/projects/_factory/cynefin")
        self.assertEqual((status, own["applies"]), (200, False))


if __name__ == "__main__":
    unittest.main()
