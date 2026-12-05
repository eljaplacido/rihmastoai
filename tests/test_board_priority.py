"""The Board's priorities, sizes and epics (FR-STA1-AC-19).

A JSON item with a priority and a size, and a Markdown check-box line "(P1) ... size: M", reach the card; priorities
rank (MoSCoW, P0-P3, high/low, numbers), a cell reads most urgent first, the epic's title, stage and owner are joined
onto its cards, the Board groups by priority, and Ask Rihma answers the highest priority open work and a card's
size. Every name here is invented.
"""

from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import board_epics, board_facts_chat, board_rank, organic_board, project_scan  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class RankTest(FactoryTestCase):
    def test_FR_STA1_AC_19_priorities_rank_on_one_scale_and_sizes_are_read(self):
        self.assertEqual([board_rank.rank(w) for w in ("must", "P0", "critical", "should", "P1", "high", "could",
                                                         "medium", "won't", "low", "P3", "1", "3", "")],
                         [0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 0, 2, None])
        self.assertIsNone(board_rank.rank("someday maybe"))
        self.assertEqual(board_rank.size("m"), "M")
        self.assertEqual(board_rank.size("5"), "5 pts")
        self.assertEqual(board_rank.from_text("(P1) Add login size: M"), ("P1", "M"))
        self.assertEqual(board_rank.from_text("[must] Ship it #S"), ("must", "S"))
        self.assertEqual(board_rank.from_text("Plain line"), ("", ""))
        cards = [{"id": "a", "priority": "low"}, {"id": "b", "priority": ""}, {"id": "c", "priority": "must"},
                 {"id": "d", "priority": "P1"}]
        self.assertEqual([c["id"] for c in board_epics.enrich(cards, [])], ["c", "d", "a", "b"])


class ScanPriorityTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)
        backlog = json.loads((self.main / "backlog.json").read_text(encoding="utf-8"))
        backlog["items"][1].update(priority="must", size="L")
        backlog["items"][2].update(priority="P2", story_points=5)
        sf.write(self.main, {"backlog.json": json.dumps(backlog, indent=1),
                             "TASKS.md": "# Tasks\n\n- [ ] (P1) Write the onboarding guide size: M\n- [x] Set up CI\n"})
        project_scan.scan(self.p, home=self.home, **DANA)

    def own(self, b, code=None, title=None):
        return next(c for c in b["cards"] if (code and c.get("code") == code) or (title and title in c["title"]))

    def test_FR_STA1_AC_19_priority_and_size_reach_the_card_and_epics_are_joined(self):
        b = organic_board.board(self.p)
        s12 = self.own(b, "S1-2")
        self.assertEqual((s12["priority"], s12["size"], s12["rank"]), ("must", "L", 0))
        self.assertEqual((s12["epic_title"], s12["epic_stage"], s12["epic_owner"]), ("Sign-in", "delivery", "Mira"))
        self.assertEqual(self.own(b, "S1-3")["size"], "5 pts")
        md = self.own(b, title="Write the onboarding guide")
        self.assertEqual((md["priority"], md["size"]), ("P1", "M"))
        self.assertEqual({e["id"]: e["stage"] for e in b["epic_list"]}, {"E-1": "delivery", "E-2": "defined"})
        ranked = [c for c in b["cards"] if c.get("rank") is not None]
        self.assertEqual([c["rank"] for c in ranked], sorted(c["rank"] for c in ranked))   # most urgent first

    def test_FR_STA1_AC_19_the_board_groups_by_priority(self):
        b = organic_board.board(self.p, "priority")
        self.assertEqual(b["by"], "priority")
        self.assertIn("priority", b["groups_by"])
        keys = {g["key"] for g in b["groups"]}
        self.assertTrue({"must", "P1", "P2", "no priority said"} <= keys)

    def test_FR_STA1_AC_19_ask_rihma_answers_the_highest_priority_and_a_cards_size(self):
        from kernel import assistant

        out = assistant.ask(self.factory, "what is the highest priority open work?", persona="developer",
                            project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        first = out["answer"].split("\n")[1]
        self.assertIn("S1-2 Remember the device", first)
        self.assertIn("must", first)
        self.assertIn("Next: open S1-2 (in progress)", out["answer"])
        self.assertEqual(out["navigate"]["control"], "board_group")
        musts = board_facts_chat.priority(self.factory, self.p, "developer", "which must-haves are open?")
        self.assertNotIn("P1", musts["answer"])
        size = assistant.ask(self.factory, "how big is S1-2?", persona="developer", project_id=self.p.pid)
        self.assertIn("size L", size["answer"])
        self.assertIn("Epic E-1 (Sign-in, delivery)", size["answer"])

    def test_FR_STA1_AC_19_no_priority_said_is_not_measured_never_guessed(self):
        p = self.factory.new_project("Plain", mode="mixed", maturity="demo")
        bf.scan_doc(p, [bf.card()])
        out = board_facts_chat.priority(self.factory, p, "developer", "what is the highest priority open work?")
        self.assertIn("not measured, never guessed", out["answer"])
