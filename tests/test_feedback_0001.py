"""FB-0001 closed the honest way (FR-FBX1): "what should I do next?" on a project still being set up, with a change
waiting on a decision, answers with numbered steps from its state and names the waiting change, never a recap; and a
fix read from a commit message is confirmed or moved back (Not fixed, with what still happens) by a person, on Your
feedback and in Ask Rihma, signed and in the ledger. Every fixture here is invented."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, feedback_loop, feedback_loop_chat, parity  # noqa: E402
from kernel.change import submit  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

NAMED = {"FB-0001": [{"commit": "c" * 40, "at": "2026-11-22T13:00:00+00:00",
                      "subject": "What next answers with steps from the state (FR-NXT1, FB-0001)"}]}


class WhatNextTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.factory.new_project("Harbour", source_kind="attached", maturity="demo")
        self.card = submit(self.p, persona="developer", person="Ida Example", text="Rename the docks page")["id"]

    def test_FR_FBX1_AC_1_what_next_on_a_project_being_set_up_with_a_change_under_way_answers_with_steps_not_a_recap(
            self):
        for persona in ("business_owner", "product_owner"):
            out = assistant.ask(self.factory, "What should I do next?", persona=persona, project_id=self.p.pid)
            self.assertRegex(out["answer"], r"^Next on Harbour, from its state now: 1\. ", persona)
            self.assertTrue(out["navigate"].get("control"), persona)
            self.assertIn(f"And {self.card} waits on you: decide it (Rename the docks page).", out["answer"], persona)
        dev = assistant.ask(self.factory, "What should I do next?", persona="developer", project_id=self.p.pid)
        self.assertRegex(dev["answer"], r"^Next on Harbour, from its state now: 1\. ")
        self.assertIn(f"{self.card} waits on a decision by the business owner or product owner", dev["answer"])


class ConfirmOrReopenTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        feedback_loop.report(self.factory, words="What next answers with a recap", person="Aino",
                             persona="business_owner")
        self.clock.advance(hours=2)
        patcher = mock.patch("kernel.feedback_commits.named", return_value=NAMED)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, question: str) -> dict:
        return feedback_loop_chat.answer(self.factory, question, None, "developer", person="Aino")

    def test_FR_FBX1_AC_2_a_person_confirms_or_reopens_a_fix_read_from_a_commit_in_the_page_and_in_ask_rihma(self):
        row = feedback_loop.items(self.factory)[0]
        self.assertEqual((row["state"], row["fix"]["confirmed"]), ("fixed", False))
        confirm = self.ask("FB-0001 is fixed")["propose"][0]["args"]
        self.assertEqual((confirm["op"], confirm["state"], confirm["commit"]), ("update_feedback", "fixed", "c" * 40))
        nonote = self.ask("FB-0001 is not fixed")
        self.assertEqual(nonote["propose"], [])
        self.assertIn("Say what still happens", nonote["answer"])
        back = self.ask("FB-0001 is not fixed: Start here still recaps the status")
        args = back["propose"][0]["args"]
        self.assertEqual((args["op"], args["state"], args["note"]),
                         ("reopen_feedback", "being fixed", "Start here still recaps the status"))
        self.assertEqual((args["call"]["method"], args["call"]["path"]), ("POST", "/api/feedback/loop/FB-0001"))
        self.assertIn("read from its commit message, not confirmed", back["answer"])
        asked = self.ask("is FB-0001 not fixed?") or {}                    # a question moves nothing
        self.assertEqual([x for x in asked.get("propose", []) if x["args"].get("op") == "reopen_feedback"], [])
        feedback_loop.update(self.factory, "FB-0001", state="being fixed", by="Aino", persona="developer",
                             note=args["note"])
        row = feedback_loop.items(self.factory)[0]
        self.assertEqual((row["state"], row["note"]), ("being fixed", "Start here still recaps the status"))
        self.assertIn("is being fixed, not fixed: nothing to move back",
                      self.ask("FB-0001 is not fixed: still")["answer"])

    def test_FR_FBX1_AC_2_your_feedback_has_confirm_fix_and_not_fixed_and_ask_does_the_same(self):
        js = (REPO_ROOT / "cockpit" / "static" / "feedback_loop.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "fbl_reopen"', js)
        self.assertIn('state: "being fixed", note: still.value.trim()', js)
        on_map = {c["id"] for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        self.assertIn("fbl_reopen", on_map)
        self.assertEqual(parity.CHAT["fbl_reopen"], ("op", "reopen_feedback"))
        self.assertEqual(parity.CHAT["fbl_confirm"], ("op", "update_feedback"))


class NotFixedRouteTest(CockpitTestCase):
    def test_FR_FBX1_AC_2_not_fixed_lands_on_the_item_s_route_in_the_person_s_name_and_ledger(self):
        feedback_loop.report(self.factory, words="The map shows nothing", person="Aino", persona="business_owner")
        feedback_loop.update(self.factory, "FB-0001", state="fixed", by="Aino", persona="developer",
                             commit="abc1234", summary="the map reads the lens")
        call = feedback_loop_chat.answer(self.factory, "FB-0001 is not fixed: the map is still empty", None,
                                         "developer", person="Aino")["propose"][0]["args"]["call"]
        status, out, _ = self.call(call["method"], call["path"], {**call.get("body", {}), "person": "Aino",
                                                                  "persona": "developer"})
        self.assertEqual(status, 200, out)
        row = feedback_loop.items(self.factory)[0]
        self.assertEqual((row["state"], row["note"], row["history"][-1]["by"]),
                         ("being fixed", "the map is still empty", "Aino"))
        events = [r["event"] for r in self.factory.project("_factory").ledger().records()]
        self.assertTrue(any(e["kind"] == "feedback_state" and e["payload"]["by"] == "Aino"
                            and e["payload"]["state"] == "being fixed" for e in events))


if __name__ == "__main__":
    unittest.main()
