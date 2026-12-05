"""Move a signal to the project it is about (FR-SIG1-AC-14): a collected signal leaves its project's counts and counts
on the other's Square, its trace says where it came from, both ledgers keep the move; a need held on the Square is
said about the project while it waits for its triage, and one routed already is refused with its change. Ask Rihma
proposes the same, or says why not. Skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_tools_base import WHO, ToolsCase, snapshot  # noqa: E402

from kernel import signal_move, signal_themes, signal_view, signals, signals_chat  # noqa: E402
from kernel.signal_sources import SignalRefused  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REF = "SS-1:r2.map-too-dark"


def refs(project) -> list[str]:
    return [r["ref"] for r in signal_themes.records(project)]


class MoveTest(ToolsCase):
    def test_FR_SIG1_AC_14_a_collected_signal_moves_with_its_origin_and_both_ledgers(self) -> None:
        self.connect("file:docs/evidence/reports.jsonl")
        self.assertIn(REF, refs(self.game))
        with self.assertRaises(SignalRefused):
            signal_move.move(self.factory, self.game, REF, to=self.ferry.pid, **WHO, why=" ")
        with self.assertRaises(SignalRefused):
            signal_move.move(self.factory, self.game, REF, to=self.game.pid, **WHO, why="same")
        out = signal_move.move(self.factory, self.game, REF, to=self.ferry.pid, **WHO,
                               why="the dark map is the ferry timetable's map")
        moved = f"moved:{self.game.pid}/{REF}"
        self.assertEqual(out["moved"], moved)
        self.assertNotIn(REF, refs(self.game))
        self.assertIn(moved, refs(self.ferry))
        sq = signal_view.square(self.factory, self.ferry.pid)
        self.assertIn(moved, [r["ref"] for r in sq["stream"]])
        self.assertIn(moved, [ref for t in sq["themes"] for ref in t["refs"]])
        t = signal_view.trace(self.factory, self.ferry, moved)
        self.assertEqual((t["moved"]["from"], t["moved"]["by"]), (self.game.pid, "Aino Example"))
        for p in (self.game, self.ferry):
            self.assertEqual(p.ledger().of_kind("signal_moved")[-1]["event"]["payload"]["signal"], REF)
        with self.assertRaises(SignalRefused):                           # moved in: move it from its origin
            signal_move.move(self.factory, self.ferry, moved, to=self.game.pid, **WHO, why="back")

    def test_FR_SIG1_AC_14_a_held_need_moves_by_its_mark_and_a_routed_one_is_refused(self) -> None:
        s = signals.receive(self.factory, "Night departures please", channel="manual", source="a call")
        out = signal_move.move_held(self.factory, s["id"], to=self.ferry.pid, **WHO, why="the ferry's timetable")
        self.assertEqual(out["to"], self.ferry.pid)
        self.assertIn(f"held:{s['id']}", refs(self.ferry))
        before = snapshot(self.factory.home)
        with self.assertRaises(SignalRefused) as same:
            signal_move.move_held(self.factory, s["id"], to=self.ferry.pid, **WHO, why="already there")
        self.assertIn("already", str(same.exception))
        self.assertEqual(snapshot(self.factory.home), before)
        routed = signals.triage(self.factory, s["id"])
        with self.assertRaises(SignalRefused) as caught:
            signal_move.move_held(self.factory, s["id"], to=self.game.pid, **WHO, why="no")
        self.assertIn(routed["routed_to"]["card"], str(caught.exception))
        self.ferry.update_meta(archived={"by": "Aino", "persona": "product_owner", "at": "x", "reason": "done"})
        other = signals.receive(self.factory, "Another need", channel="manual", source="a call")
        with self.assertRaises(SignalRefused):
            signal_move.move_held(self.factory, other["id"], to=self.ferry.pid, **WHO, why="archived")

    def test_FR_SIG1_AC_14_ask_rihma_proposes_the_move_or_says_why_not(self) -> None:
        self.connect("file:docs/evidence/reports.jsonl")
        out = signals_chat.answer(self.factory, f"move {REF} to Ferry timetable", self.game, "product_owner")
        ops = [p["args"] for p in out["propose"] if p.get("action") != "open"]
        self.assertEqual([(a["op"], a["verdict"], a["to"]) for a in ops], [("mark_signal", "move", self.ferry.pid)])
        s = signals.receive(self.factory, "Night departures please", channel="manual", source="a call",
                            project=self.ferry.pid)
        signals.triage(self.factory, s["id"])
        no = signals_chat.answer(self.factory, f"move {s['id']} to Lakeside Village", None, "product_owner")
        self.assertIn("cannot move", no["answer"])
        self.assertEqual([p for p in no["propose"] if p.get("action") != "open"], [])

    def test_FR_SIG1_AC_14_archived_origin_is_refused_with_no_disk_writes(self) -> None:
        self.connect("file:docs/evidence/reports.jsonl")
        self.game.update_meta(archived={"by": "Aino", "persona": "product_owner", "at": "x", "reason": "done"})
        before = snapshot(self.factory.home)
        with self.assertRaises(SignalRefused):
            signal_move.move(self.factory, self.game, REF, to=self.ferry.pid, **WHO, why="archived origin")
        self.assertEqual(snapshot(self.factory.home), before)

    def test_FR_SIG1_AC_14_ui_excludes_held_project_and_traces_moved_or_held_source(self) -> None:
        move_js = (ROOT / "cockpit" / "static" / "signal_move.js").read_text(encoding="utf-8")
        screens_js = (ROOT / "cockpit" / "static" / "screens.js").read_text(encoding="utf-8")
        sq_js = (ROOT / "cockpit" / "static" / "square_signals.js").read_text(encoding="utf-8")
        self.assertIn("others(pid)", move_js)
        self.assertNotIn('others(held ? "" : pid)', move_js)
        self.assertIn('moveControl(s.project || "", s.id', screens_js)
        self.assertIn("t.moved ?", sq_js)
        self.assertIn('r.label || "the reports testers filed on Try it"', sq_js)


if __name__ == "__main__":
    unittest.main()
