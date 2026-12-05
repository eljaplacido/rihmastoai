"""Feedback that reports back, several at a time (M-262, FB-0011, FR-FBL2): open items closed in one signed batch with
one reason (one ledger record for the batch, one per item), what cannot move left with why; Ask Rihma proposes the
batch from the person's words and ends "what happened to my feedback?" with the next step from the list. Invented
fixtures."""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import feedback_close, feedback_loop, feedback_loop_chat  # noqa: E402

WORDS = ("The map shows nothing on Needs attention", "The map is empty after a scan", "Health says nothing useful",
         "The board is empty")


class BatchCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch("kernel.feedback_commits.named", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        for words in WORDS:
            feedback_loop.report(self.factory, words=words, person="Aino", persona="business_owner")

    def kinds(self) -> list[str]:
        return [r["event"]["kind"] for r in self.factory.project("_factory").ledger().records()]

    def ask(self, question: str) -> dict:
        return feedback_loop_chat.answer(self.factory, question, None, "developer", person="Aino")


class CloseManyTest(BatchCase):
    def test_FR_FBL2_AC_4_open_items_close_in_one_signed_batch_and_what_cannot_move_is_left_with_why(self):
        feedback_loop.update(self.factory, "FB-0004", state="fixed", by="Aino", persona="developer", commit="abc1234")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_close.close_many(self.factory, ["FB-0001"], state="closed", person="Aino", persona="developer")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_close.close_many(self.factory, ["FB-0001"], state="closed", note="dup", person="claude-code",
                                      persona="")
        before = self.kinds().count("feedback_state")
        out = feedback_close.close_many(self.factory, ["FB-0001", "fb-0002", "FB-0004", "FB-0009"], state="closed",
                                        note="duplicates of FB-0003", person="Aino", persona="developer")
        self.assertEqual([m["id"] for m in out["moved"]], ["FB-0001", "FB-0002"])
        self.assertEqual({x["id"] for x in out["left"]}, {"FB-0004", "FB-0009"})
        self.assertIn("2 moved to closed", out["said"])
        self.assertEqual(self.kinds().count("feedback_batch"), 1)
        self.assertEqual(self.kinds().count("feedback_state") - before, 2)
        batch = self.factory.project("_factory").ledger().of_kind("feedback_batch")[-1]["event"]["payload"]
        self.assertEqual((batch["by"], batch["persona"], batch["moved"]), ("Aino", "developer", ["FB-0001", "FB-0002"]))

    def test_FR_FBL2_AC_4_a_batch_confirms_fixes_and_fixes_in_a_named_commit(self):
        out = feedback_close.close_many(self.factory, ["FB-0001", "FB-0002"], state="fixed", commit="abc1234",
                                        person="Aino", persona="developer")
        self.assertEqual([m["state"] for m in out["moved"]], ["fixed", "fixed"])
        out = feedback_close.close_many(self.factory, ["FB-0001", "FB-0002", "FB-0003"], state="confirm",
                                        person="Aino", persona="developer")
        self.assertEqual([m["id"] for m in out["moved"]], ["FB-0001", "FB-0002"])
        self.assertEqual(out["left"][0]["id"], "FB-0003")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_close.close_many(self.factory, [f"FB-{n:04d}" for n in range(1, 60)], state="closed",
                                      note="too many", person="Aino", persona="developer")


class BatchChatTest(BatchCase):
    def test_FR_FBL2_AC_5_close_the_received_ones_that_name_words_is_one_batch_and_says_which_stay_open(self):
        got = self.ask("close the received ones that mention the map: duplicates of FB-0003")
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["state"], args["ids"]), ("batch_feedback", "closed", ["FB-0002", "FB-0001"])
                         if args["ids"][0] == "FB-0002" else ("batch_feedback", "closed", ["FB-0001", "FB-0002"]))
        self.assertEqual(args["note"], "duplicates of FB-0003")
        self.assertEqual((args["call"]["method"], args["call"]["path"]), ("POST", "/api/feedback/loop/batch"))
        self.assertIn("Still open: ", got["answer"])
        self.assertIn("FB-0003", got["answer"].split("Still open:")[1])
        many = self.ask("close FB-0001, FB-0002 and FB-0004: no longer relevant")["propose"][0]["args"]
        self.assertEqual((many["ids"], many["state"]), (["FB-0001", "FB-0002", "FB-0004"], "closed"))
        wont = self.ask("won't fix FB-0001 and FB-0002: out of scope")["propose"][0]["args"]
        self.assertEqual((wont["ids"], wont["state"], wont["note"]), (["FB-0001", "FB-0002"], "won't fix",
                                                                       "out of scope"))

    def test_FR_FBL2_AC_5_confirm_the_fixed_ones_takes_those_running_here(self):
        feedback_loop.update(self.factory, "FB-0001", state="fixed", by="Aino", persona="developer", commit="abc1234")
        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="Aino", persona="developer", commit="def5678")
        live = {"abc1234": True, "def5678": False}
        with mock.patch("kernel.feedback_loop.live_here", side_effect=lambda c: live[c]):
            got = self.ask("confirm the fixed ones")
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["state"], args["ids"]), ("batch_feedback", "confirm", ["FB-0001"]))
        self.assertIn("1 more stay fixed", got["answer"])

    def test_FR_FBL2_AC_5_what_happened_to_my_feedback_ends_with_the_next_step_from_the_list(self):
        got = self.ask("what happened to my feedback?")
        self.assertIn("0 closed", got["answer"])
        self.assertIn("Next: 4 received: say \"take FB-", got["answer"])
        feedback_loop.update(self.factory, "FB-0001", state="fixed", by="Aino", persona="developer", commit="abc1234")
        with mock.patch("kernel.feedback_loop.live_here", return_value=True):
            got = self.ask("what happened to my feedback?")
        self.assertIn("Next: 1 fixed and running here wait for your word", got["answer"])


class BatchRouteTest(CockpitTestCase):
    def test_FR_FBL2_AC_4_the_batch_route_is_signed_and_refuses_what_is_not_whole(self):
        for words in WORDS[:2]:
            feedback_loop.report(self.factory, words=words, person="Aino", persona="business_owner")
        signer = {"person": "Aino", "persona": "developer"}
        status, out, _ = self.call("POST", "/api/feedback/loop/batch", {"ids": ["FB-0001"], "state": "closed",
                                                                       **signer})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("POST", "/api/feedback/loop/batch", {"ids": "FB-0001", "state": "closed",
                                                                       "note": "dup", **signer})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("POST", "/api/feedback/loop/batch", {"ids": ["FB-0001", "FB-0002"],
                                                                       "state": "closed", "note": "dup", **signer})
        self.assertEqual((status, len(out["moved"])), (200, 2), out)
        self.assertEqual({r["state"] for r in feedback_loop.items(self.factory)}, {"closed"})


if __name__ == "__main__":
    unittest.main()
