"""A person's verdict on feedback (M-105, FR-FBL2): it works and is closed, closed without a fix, or opened again;
signed and ledgered; only a person confirms; a reopened item is not fixed again by its old commit; Ask Rihma proposes
each by rule; an agent files feedback over MCP for its operator. Invented fixtures."""

from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import feedback_loop, feedback_loop_chat, feedback_verdict  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

SHA = "c" * 40
NAMED = {"FB-0001": [{"commit": SHA, "at": "2026-11-22T12:30:00+00:00", "subject": "What next answers with steps"}]}


def ledger(factory) -> list[dict]:
    return [r["event"] for r in factory.project("_factory").ledger().records()]


class VerdictCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch("kernel.feedback_commits.named", return_value={})
        self.named = patcher.start()
        self.addCleanup(patcher.stop)
        for words in ("The map shows nothing", "Health says nothing useful", "The board is empty"):
            feedback_loop.report(self.factory, words=words, person="Aino", persona="business_owner")

    def row(self, fid: str) -> dict:
        return next(r for r in feedback_loop.items(self.factory) if r["id"] == fid)


class ConfirmTest(VerdictCase):
    def test_FR_FBL2_AC_1_a_fixed_item_is_closed_as_working_by_a_person_signed_and_ledgered(self):
        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="claude-code for Aino", commit="abc1234",
                             summary="Health explains each failure")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_verdict.confirm(self.factory, "FB-0002", person="claude-code for Aino", persona="developer")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_verdict.confirm(self.factory, "FB-0001", person="Aino", persona="developer")   # not fixed
        out = feedback_verdict.confirm(self.factory, "FB-0002", person="Aino", persona="developer")
        self.assertEqual((out["state"], out["fix"]["confirmed"], out["fix"]["confirmed_by"]), ("closed", True, "Aino"))
        self.assertEqual(out["history"][-1]["how"], "confirmed")
        moved = [e["payload"] for e in ledger(self.factory) if e["kind"] == "feedback_state"][-1]
        self.assertEqual((moved["how"], moved["by"], moved["persona"], moved["state"]),
                         ("confirmed", "Aino", "developer", "closed"))
        self.assertEqual(feedback_loop.counts(self.factory)["closed"], 1)
        self.assertIn("confirmed working by Aino", feedback_loop.said(self.row("FB-0002")))

    def test_FR_FBL2_AC_1_a_fix_read_from_a_commit_is_confirmed_and_never_read_back_as_unconfirmed(self):
        self.named.return_value = NAMED
        self.assertEqual(self.row("FB-0001")["fix"]["confirmed"], False)
        out = feedback_verdict.confirm(self.factory, "FB-0001", person="Aino", persona="product_owner")
        self.assertEqual((out["state"], out["fix"]["commit"], out["fix"]["confirmed"]), ("closed", SHA, True))
        self.assertEqual(self.row("FB-0001")["state"], "closed")


class CloseReopenTest(VerdictCase):
    def test_FR_FBL2_AC_2_an_open_item_is_closed_without_a_fix_only_with_why(self):
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_verdict.close(self.factory, "FB-0001", person="Aino", persona="developer", note=" ")
        out = feedback_verdict.close(self.factory, "FB-0001", person="Aino", persona="developer",
                                     note="a duplicate of FB-0003")
        self.assertEqual((out["state"], out["note"], out["history"][-1]["how"]),
                         ("closed", "a duplicate of FB-0003", "closed"))
        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="Aino", persona="developer", commit="abc1234")
        with self.assertRaises(feedback_loop.LoopRefused):                 # a fixed one is confirmed, not closed
            feedback_verdict.close(self.factory, "FB-0002", person="Aino", persona="developer", note="done")
        with self.assertRaises(feedback_loop.LoopRefused):                  # update never closes
            feedback_loop.update(self.factory, "FB-0003", state="closed", by="Aino", persona="developer")

    def test_FR_FBL2_AC_3_reopen_goes_back_to_received_keeps_the_fix_and_is_not_rederived_from_its_old_commit(self):
        self.named.return_value = NAMED
        feedback_loop.update(self.factory, "FB-0002", state="won't fix", by="Aino", persona="developer",
                             note="out of scope")
        with self.assertRaises(feedback_loop.LoopRefused):
            feedback_verdict.reopen(self.factory, "FB-0002", person="Aino", persona="developer", note="")
        with self.assertRaises(feedback_loop.LoopRefused):                 # received is open already
            feedback_verdict.reopen(self.factory, "FB-0003", person="Aino", persona="developer", note="again")
        back = feedback_verdict.reopen(self.factory, "FB-0002", person="Aino", persona="developer",
                                       note="customers still ask")
        self.assertEqual((back["state"], back["history"][-1]["how"]), ("received", "reopened"))
        feedback_verdict.confirm(self.factory, "FB-0001", person="Aino", persona="developer")
        self.clock.advance(hours=1)
        again = feedback_verdict.reopen(self.factory, "FB-0001", person="Aino", persona="developer",
                                        note="the recap is back")
        self.assertEqual(again["fixes_before"][0]["commit"], SHA)
        self.assertNotIn("fix", again)
        self.assertEqual(self.row("FB-0001")["state"], "received")          # its old commit does not fix it again
        hows = [e["payload"].get("how") for e in ledger(self.factory) if e["kind"] == "feedback_state"]
        self.assertEqual(hows.count("reopened"), 2)


class VerdictChatTest(VerdictCase):
    def ask(self, question: str) -> dict:
        return feedback_loop_chat.answer(self.factory, question, None, "developer", person="Aino")

    def test_FR_FBL2_AC_5_ask_rihma_proposes_works_close_and_reopen_on_the_items_route(self):
        from cockpit import server

        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="Aino", persona="developer", commit="abc1234")
        feedback_loop.update(self.factory, "FB-0003", state="won't fix", by="Aino", persona="developer", note="no")
        cases = (("FB-0002 works", "confirm_feedback", {"state": "confirm"}),
                 ("confirm FB-0002", "confirm_feedback", {"state": "confirm"}),
                 ("close FB-0001, duplicate", "close_feedback", {"state": "close", "note": "duplicate"}),
                 ("reopen FB-0003: customers still ask", "reopen_closed_feedback",
                  {"state": "reopen", "note": "customers still ask"}))
        for question, op, want in cases:
            args = self.ask(question)["propose"][0]["args"]
            self.assertEqual(args["op"], op, question)
            self.assertEqual({k: args.get(k) for k in want}, want, question)
            self.assertEqual(server._route("POST", args["call"]["path"])[1], "post_feedback_loop_item")
        self.assertEqual(self.ask("reopen FB-0003")["propose"], [])            # without what still happens
        self.assertIn("still happens", self.ask("reopen FB-0003")["answer"])
        for not_a_move in ("does FB-0002 work?", "FB-0002 doesn't work", "is FB-0001 closed?"):
            got = self.ask(not_a_move) or {}
            ops = [x["args"].get("op") for x in got.get("propose", [])]
            self.assertFalse({"confirm_feedback", "close_feedback", "reopen_closed_feedback"} & set(ops), not_a_move)

    def test_FR_FBL2_AC_5_which_feedback_waits_for_my_confirmation_lists_fixed_items_live_here_first(self):
        none = self.ask("which feedback waits for my confirmation?")
        self.assertIn("Nothing waits for your confirmation", none["answer"])
        feedback_loop.update(self.factory, "FB-0002", state="fixed", by="Aino", persona="developer", commit="abc1234")
        feedback_loop.update(self.factory, "FB-0003", state="fixed", by="Aino", persona="developer", commit="def5678")
        live = {"abc1234": False, "def5678": True}
        with mock.patch("kernel.feedback_loop.live_here", side_effect=lambda c: live[c]):
            got = self.ask("which feedback waits for my confirmation?")
        self.assertIn("2 fixed and waiting", got["answer"])
        self.assertLess(got["answer"].index("FB-0003"), got["answer"].index("FB-0002"))   # live here first
        self.assertEqual([p["args"]["feedback"] for p in got["propose"]], ["FB-0003"])
        self.assertEqual(got["propose"][0]["args"]["op"], "confirm_feedback")


class VerdictRouteTest(CockpitTestCase):
    def test_FR_FBL2_AC_1_confirm_close_and_reopen_land_on_the_items_route_signed(self):
        signer = {"person": "Aino", "persona": "developer"}
        for words in ("The map shows nothing", "Health says nothing"):
            feedback_loop.report(self.factory, words=words, person="Aino", persona="business_owner")
        feedback_loop.update(self.factory, "FB-0001", state="fixed", by="Aino", persona="developer", commit="abc1234")
        status, out, _ = self.call("POST", "/api/feedback/loop/FB-0001", {"state": "confirm", **signer})
        self.assertEqual((status, out["state"]), (200, "closed"), out)
        status, out, _ = self.call("POST", "/api/feedback/loop/FB-0002", {"state": "close", **signer})
        self.assertEqual(status, 400, out)                                   # no reason
        status, out, _ = self.call("POST", "/api/feedback/loop/FB-0002", {"state": "close", "note": "duplicate",
                                                                          **signer})
        self.assertEqual((status, out["state"]), (200, "closed"), out)
        status, out, _ = self.call("POST", "/api/feedback/loop/FB-0001", {"state": "reopen", "note": "it came back",
                                                                          **signer})
        self.assertEqual((status, out["state"]), (200, "received"), out)


class AgentFilesTest(FactoryTestCase):
    def test_FR_FBL2_AC_6_an_agent_files_feedback_over_mcp_signed_for_its_operator(self):
        from mcp.server import TOOLS, RihmaMCP

        self.assertFalse(TOOLS["rihma_feedback_report"]["read"])
        p = self.factory.new_project("Rihmasto work")
        server = RihmaMCP(self.factory, person="Tessa", persona="developer", lanes_root=self.tmp / "no-lanes")
        got = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "rihma_feedback_report",
                                        "arguments": {"pid": p.pid, "words": "The Board takes a minute to open",
                                                      "where": "#/board", "agent": "claude-code"}}})
        body = json.loads(got["result"]["content"][0]["text"])
        item = body["feedback"]
        self.assertEqual((item["source"], item["person"], item["persona"], item["state"]),
                         ("agent", "Tessa", "developer", "received"))
        self.assertEqual(item["where"]["agent"], "claude-code")
        opened = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                "params": {"name": "rihma_feedback_open", "arguments": {}}})
        self.assertIn(item["id"], opened["result"]["content"][0]["text"])
        fixed = TOOLS["rihma_feedback_fixed"]["params"]["state"]
        self.assertEqual(sorted(fixed.get("enum") or []), ["being fixed", "fixed"])   # only a person closes


class PageTest(unittest.TestCase):
    def test_FR_FBL2_AC_7_your_feedback_has_the_verdicts_and_the_batch_and_the_map_points_at_them(self):
        from kernel import parity

        js = (REPO_ROOT / "cockpit" / "static" / "feedback_actions.js").read_text(encoding="utf-8")
        page = (REPO_ROOT / "cockpit" / "static" / "feedback_loop.js").read_text(encoding="utf-8")
        self.assertIn('from "./feedback_actions.js"', page)
        on_map = {c["id"]: c for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        for control, op in (("fbl_works", "confirm_feedback"), ("fbl_close", "close_feedback"),
                            ("fbl_reopen_closed", "reopen_closed_feedback"), ("fbl_batch", "batch_feedback")):
            self.assertIn(f'"data-control": "{control}"', js)
            self.assertIn(control, on_map)
            self.assertEqual(parity.CHAT[control], ("op", op))
        self.assertIn("/api/feedback/loop/batch", js)
        self.assertIn("signed()", js)
        self.assertIn('"closed": "good"', page)


if __name__ == "__main__":
    unittest.main()
