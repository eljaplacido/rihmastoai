"""FR-OBD1-AC-2: moving a card on the organic board is one click, signed and ledgered, and the source stays master.

A card of the scan is moved by a named person through the cockpit's route, through Ask Rihma's proposal (whose call is
the route's) and through the command line; each is kept in Rihmasto's records, never in the project's files. Every
project and card here is invented in a temp folder.
"""

from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import board_more_cards, board_move_chat, board_moves, organic_board  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class MoveCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        board_more_cards.clear_cache()
        self.p = self.new(title="Bookings")
        self.cards = [bf.card(), bf.card("own-000000000002", "S1-2", "Remember the device", "in_progress", "doing"),
                      bf.card("own-000000000003", "S1-3", "Monthly report export", "review", "review")]
        bf.scan_doc(self.p, self.cards, number=1)

    def moved(self):
        return {c["id"]: c for c in organic_board.board(self.p)["cards"]}

    def kinds(self):
        return [r["event"]["kind"] for r in self.p.ledger().records()]


class MoveTest(MoveCase):
    def test_FR_OBD1_AC_2_a_signed_move_changes_the_column_and_the_counts_and_is_ledgered(self):
        before = organic_board.board(self.p)["counts"]
        out = board_moves.move(self.p, bf.CARD, "review", **DANA)
        self.assertIn("source still says todo", out["said"])
        card = self.moved()[bf.CARD]
        self.assertEqual(card["column"], "review")
        self.assertEqual((card["moved"]["by"], card["moved"]["source_says"]), ("Dana Example", "todo"))
        after = organic_board.board(self.p)["counts"]
        self.assertEqual((after["backlog"], after["review"]), (before["backlog"] - 1, before["review"] + 1))
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["to"], rec["payload"]["person"]),
                         ("board_card_moved", "review", "Dana Example"))
        self.assertTrue(self.p.path("board_moves.json").exists())   # Rihmasto's own record of the project

    def test_FR_OBD1_AC_2_no_person_an_unknown_column_or_card_is_refused_and_writes_nothing(self):
        n = len(self.p.ledger().records())
        with self.assertRaises(DecisionRefused):
            board_moves.move(self.p, bf.CARD, "review", person="", persona="developer")
        with self.assertRaises(ValueError):
            board_moves.move(self.p, bf.CARD, "shipped", **DANA)
        with self.assertRaises(KeyError):
            board_moves.move(self.p, "own-nope", "done", **DANA)
        self.assertEqual(len(self.p.ledger().records()), n)
        self.assertFalse(self.p.path("board_moves.json").exists())

    def test_FR_OBD1_AC_2_a_source_that_says_something_else_makes_the_move_lapse(self):
        board_moves.move(self.p, bf.CARD, "done", **DANA)
        changed = [dict(self.cards[0], status="doing", column="in_progress"), *self.cards[1:]]
        bf.scan_doc(self.p, changed, number=2)                       # a rescan reads another word for it
        card = self.moved()[bf.CARD]
        self.assertEqual(card["column"], "in_progress")             # the source is master again
        self.assertNotIn("moved", card)
        self.assertEqual(card["move_lapsed"]["said"], "the source now says doing")

    def test_FR_OBD1_AC_2_undo_takes_the_move_back_and_is_ledgered(self):
        board_moves.move(self.p, bf.CARD, "done", **DANA)
        board_moves.undo(self.p, bf.CARD, **DANA)
        self.assertEqual(self.moved()[bf.CARD]["column"], "backlog")
        self.assertEqual(self.kinds()[-2:], ["board_card_moved", "board_card_unmoved"])
        with self.assertRaises(KeyError):
            board_moves.undo(self.p, bf.CARD, **DANA)

    def test_FR_OBD1_AC_2_the_kept_scan_itself_is_never_changed(self):
        board_moves.move(self.p, bf.CARD, "done", **DANA)
        self.moved()
        kept = json.loads(self.p.path("scans", "SCAN-0001.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["cards"][0]["column"], "backlog")


class ChatAndCliTest(MoveCase):
    def test_FR_OBD1_AC_2_ask_rihma_proposes_the_move_and_confirm_calls_the_route(self):
        from cockpit import server

        out = board_move_chat.answer(self.factory, "move S1-1 to review", self.p, "developer")
        prop = out["propose"][0]
        self.assertEqual((prop["args"]["op"], prop["args"]["card"], prop["args"]["to"]),
                         ("move_board_card", bf.CARD, "review"))
        call = prop["args"]["call"]
        self.assertEqual((call["method"], call["path"]), ("POST", f"/api/projects/{self.p.pid}/board/organic/move"))
        self.assertEqual(call["body"], {"card": bf.CARD, "to": "review"})
        self.assertEqual(server._route("POST", call["path"])[1], "post_board_move")
        by_title = board_move_chat.answer(self.factory, 'mark "Remember the device" as done', self.p, "developer")
        self.assertEqual(by_title["propose"][0]["args"]["card"], "own-000000000002")

    def test_FR_OBD1_AC_2_an_ambiguous_request_lists_the_candidates_and_never_scanned_proposes_the_scan(self):
        bf.scan_doc(self.p, [*self.cards, bf.card("own-000000000004", "S1-4", "Report filters", "backlog")], number=2)
        out = board_move_chat.answer(self.factory, "move the report card to done", self.p, "developer")
        self.assertEqual(out["propose"], [])
        self.assertIn("S1-3", out["answer"])
        self.assertIn("S1-4", out["answer"])
        fresh = self.new(title="Fresh")
        never = board_move_chat.answer(self.factory, "move the login card to done", fresh, "developer")
        self.assertEqual(never["propose"][0]["args"]["op"], "scan_project")
        self.assertIsNone(board_move_chat.answer(self.factory, "mark T-001 as done", fresh, "developer"))

    def test_FR_OBD1_AC_2_the_whole_ask_chain_takes_the_move(self):
        from kernel import assistant

        out = assistant.ask(self.factory, "move S1-1 to review", project_id=self.p.pid, persona="developer")
        self.assertEqual(out["propose"][0]["args"]["op"], "move_board_card")

    def test_FR_OBD1_AC_2_the_command_line_writes_the_same_record(self):
        from kernel.cli import main

        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            code = main(["--home", str(self.factory.home), "board", "move", self.p.pid, "S1-1", "done", "--person",
                         "Dana Example", "--persona", "developer"])
        self.assertEqual(code, 0, err.getvalue())
        kept = self.p.read("board_moves.json")
        self.assertEqual((kept[bf.CARD]["to"], kept[bf.CARD]["person"]), ("done", "Dana Example"))
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = main(["--home", str(self.factory.home), "board", "move", self.p.pid, "S9-9", "done", "--person",
                         "Dana Example", "--persona", "developer"])
        self.assertEqual(code, 2)
        self.assertIn("no single card S9-9", err.getvalue())


class RouteTest(CockpitTestCase):
    def test_FR_OBD1_AC_2_the_route_moves_signed_and_refuses_no_person(self):
        p = self.new(title="Bookings")
        bf.scan_doc(p, [bf.card()], number=1)
        path = f"/api/projects/{p.pid}/board/organic"
        status, out, _ = self.call("POST", path + "/move", {"card": bf.CARD, "to": "done", "person": "",
                                                            "persona": "developer"})
        self.assertEqual(status, 403, out)
        self.assertFalse(p.path("board_moves.json").exists())
        status, out, _ = self.call("POST", path + "/move", {"card": bf.CARD, "to": "done", **DANA})
        self.assertEqual(status, 200, out)
        status, b, _ = self.call("GET", path)
        self.assertEqual(b["counts"]["done"], 1)
        status, out, _ = self.call("POST", path + "/move", {"card": "own-nope", "to": "done", **DANA})
        self.assertEqual(status, 404, out)
        status, out, _ = self.call("POST", path + "/unmove", {"card": bf.CARD, **DANA})
        self.assertEqual(status, 200, out)


if __name__ == "__main__":
    import unittest

    unittest.main()
