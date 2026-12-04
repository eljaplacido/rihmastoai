"""A person's marks on a collected signal (FR-SGA1): the loop's Told step read from the records, never assumed; a
fixed signal reopened and a noise mark undone, each signed and kept in the ledger; Ask Rihma proposes each from the
record or says why not. The game of tests/signal_fixture.py; skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_act_fixture import NOTES, WHO, SquareBase  # noqa: E402

from kernel import assistant_ops, signal_adapters, signal_loop, signal_marks, signal_sources  # noqa: E402
from kernel import signal_themes, signal_view, signals_chat  # noqa: E402

FIXED = "SS-1:r1.boat-sinks"
OPEN = "SS-1:r3.dock-rope"


class ToldStepTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()

    def step(self, ref: str) -> dict:
        return next(s for s in signal_view.trace(self.factory, self.game, ref)["loop"] if s["id"] == "told")

    def test_FR_SGA1_AC_3_the_told_step_is_read_from_the_records_for_each_kind_of_source(self):
        fixed, waiting = self.step(FIXED), self.step(OPEN)
        self.assertEqual(fixed["state"], "not_measured")                 # a file of reports keeps no "told"
        self.assertIn("Mark as told", fixed["said"])
        self.assertEqual((fixed["label"], fixed["plain_label"]), ("Told", "Said back"))
        self.assertEqual(waiting["state"], "waiting")                    # not fixed yet
        own = signal_marks.told_step(self.game, {"ref": "SS-9:FB-0001", "family": "rihmasto", "status": "fixed"})
        self.assertEqual((own["state"], own["href"]), ("look", "#/feedback"))   # shown, not confirmed read
        decided = self.tryit("The map is too dark", decide=True)
        tried = self.step(f"tryit:{decided}")
        self.assertEqual(tried["state"], "look")                         # shown in the tester's own reports
        self.assertIn("not confirmed read", tried["said"])

    def test_FR_SGA1_AC_3_a_closed_github_issue_tells_its_author(self):
        f = signal_adapters.RUNNER["gh"]
        self.addCleanup(signal_adapters.RUNNER.__setitem__, "gh", f)
        signal_adapters.RUNNER["gh"] = lambda argv: (0, '[{"number": 7, "title": "Crash on start", "state": "CLOSED", '
                                                    '"createdAt": "2026-11-20T08:00:00Z", "labels": [], '
                                                    '"author": {"login": "a-player"}, "url": "https://example.invalid/7"}]')
        with signal_sources.updating_json(self.game.path(signal_sources.FILE), {"n": 0, "sources": []}) as book:
            book["n"] += 1
            book["sources"].append({"id": "SS-2", "key": "github", "family": "issues", "adapter": "github_issues",
                                    "label": "GitHub issues", "where": "someone/game", "state": "connected"})
        signal_sources.read(self.factory, self.game, "SS-2", **WHO)
        step = self.step("SS-2:#7")
        self.assertEqual(step["state"], "ok")
        self.assertIn("closed on GitHub", step["said"])

    def test_FR_SGA1_AC_3_a_told_mark_makes_the_step_ok_with_who_and_how_and_the_flow_counts_it(self):
        before = {s["id"]: s["count"] for s in signal_view.square(self.factory, self.game.pid)["flow"]["steps"]}
        out = signal_marks.told(self.factory, self.game, FIXED, **WHO, how="replied in the player forum")
        self.assertEqual(out["told"]["by"], "Aino Example")
        step = self.step(FIXED)
        self.assertEqual(step["state"], "ok")
        self.assertIn("Aino Example: replied in the player forum", step["said"])
        after = {s["id"]: s["count"] for s in signal_view.square(self.factory, self.game.pid)["flow"]["steps"]}
        self.assertEqual(after["told"], before["told"] + 1)
        self.assertIn("signal_told", self.kinds())
        loop = signal_view.trace(self.factory, self.game, FIXED)["loop"]
        self.assertIn("; told: told by Aino Example", signal_loop.summary(loop))   # its own clause, after running
        self.assertNotIn("next: told", signal_loop.summary(loop))
        with self.assertRaises(signal_sources.SignalRefused):          # how is said
            signal_marks.told(self.factory, self.game, FIXED, **WHO, how=" ")
        with self.assertRaises(signal_sources.SignalRefused):          # a person signs it
            signal_marks.told(self.factory, self.game, FIXED, person="agent", persona="developer", how="x")
        with self.assertRaises(KeyError):
            signal_marks.told(self.factory, self.game, "SS-1:nothing", **WHO, how="x")


class ReopenUnmarkTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()

    def boats(self) -> dict:
        return next(t for t in signal_themes.themes(self.game, self.factory.clock.stamp()) if t["key"] == "area:boats")

    def test_FR_SGA1_AC_4_reopen_counts_a_fixed_signal_open_until_a_newer_fix_and_is_signed(self):
        with self.assertRaises(signal_sources.SignalRefused):          # an open one has nothing to reopen
            signal_marks.reopen(self.factory, self.game, OPEN, **WHO, why="still")
        with self.assertRaises(signal_sources.SignalRefused):          # why is said
            signal_marks.reopen(self.factory, self.game, FIXED, **WHO, why="")
        self.assertEqual((self.boats()["open"], self.boats()["fixed"]), (1, 1))
        flow = signal_view.square(self.factory, self.game.pid)["flow"]
        signal_marks.reopen(self.factory, self.game, FIXED, **WHO, why="it sinks again when loaded with fish")
        self.assertEqual((self.boats()["open"], self.boats()["fixed"]), (2, 0))
        after = signal_view.square(self.factory, self.game.pid)["flow"]
        self.assertEqual(after["open"], flow["open"] + 1)
        t = signal_view.trace(self.factory, self.game, FIXED)
        self.assertEqual(t["marks"]["reopened"]["by"], "Aino Example")
        self.assertEqual(t["record"]["status"], "open")
        self.assertIn("reopened", [h["what"] for h in t["marks"]["history"]])
        self.assertEqual(self.events("signal_reopened")[0]["person"], "Aino Example")
        with self.assertRaises(signal_sources.SignalRefused):          # reopened already
            signal_marks.reopen(self.factory, self.game, FIXED, **WHO, why="again")
        # the source names a newer fix: the reopen no longer holds
        rec = next(r for r in signal_themes.records(self.game, marked=False) if r["ref"] == FIXED)
        self.assertEqual(signal_marks.apply(self.game, [rec | {"fixed_commit": "abcdef1234"}])[0]["status"], "fixed")

    def test_FR_SGA1_AC_4_not_noise_after_all_restores_the_counts_and_keeps_the_mark_in_the_ledger(self):
        signal_themes.mark_noise(self.factory, self.game, OPEN, **WHO, reason="a duplicate")
        self.assertEqual(self.boats()["total"], 1)
        with self.assertRaises(signal_sources.SignalRefused):
            signal_marks.unmark_noise(self.factory, self.game, FIXED, **WHO, why="never was")
        out = signal_marks.unmark_noise(self.factory, self.game, OPEN, **WHO, why="a different rope")
        self.assertEqual(out["was"]["why"], "a duplicate")
        self.assertEqual(self.boats()["total"], 2)
        self.assertEqual(self.events("signal_unmarked")[0]["was"]["by"], "Aino Example")
        history = [h["what"] for h in signal_view.trace(self.factory, self.game, OPEN)["marks"]["history"]]
        self.assertEqual(history, ["marked noise", "not noise after all"])


class MarksChatTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.connect(NOTES)

    def ops(self, out: dict) -> list:
        return [(p["args"]["op"], p["args"].get("signal")) for p in out["propose"] if p.get("action") == "act"]

    def test_FR_SGA1_AC_4_ask_rihma_proposes_told_reopen_and_not_noise_from_the_record_or_says_why_not(self):
        told = signals_chat.answer(self.factory, f"{FIXED} was told: replied in the player forum", self.game,
                                   "product_owner")
        self.assertEqual(self.ops(told), [("mark_signal_told", FIXED)])
        self.assertEqual(told["propose"][0]["args"]["how"], "replied in the player forum")
        self.assertEqual(told["navigate"]["control"], "signal_told")
        asked = signals_chat.answer(self.factory, f"was {FIXED} told?", self.game, "product_owner")
        self.assertEqual(self.ops(asked), [])
        self.assertIn("Mark as told", asked["answer"])
        reopen = signals_chat.answer(self.factory, f"reopen {FIXED}: it sinks again", self.game, "developer")
        self.assertEqual(self.ops(reopen), [("reopen_signal", FIXED)])
        self.assertEqual(reopen["propose"][0]["args"]["why"], "it sinks again")
        refused = signals_chat.answer(self.factory, f"reopen {OPEN}: still happens", self.game, "developer")
        self.assertEqual(self.ops(refused), [])
        self.assertIn(f"{OPEN} is still open: nothing to reopen", refused["answer"])
        nowords = signals_chat.answer(self.factory, f"reopen {FIXED}", self.game, "developer")
        self.assertIn("Say what still happens", nowords["answer"])
        unmarked = signals_chat.answer(self.factory, f"{OPEN} is not noise: a real rope bug", self.game, "developer")
        self.assertIn("is not marked noise", unmarked["answer"])
        signal_themes.mark_noise(self.factory, self.game, OPEN, **WHO, reason="a duplicate")
        unmark = signals_chat.answer(self.factory, f"{OPEN} is not noise after all: a real rope bug", self.game,
                                     "developer")
        self.assertEqual(self.ops(unmark), [("unmark_signal", OPEN)])
        for op in ("mark_signal_told", "reopen_signal", "unmark_signal"):
            self.assertIn(op, assistant_ops.OPS)
        from kernel import assistant_chain

        chained = assistant_chain.first(self.factory, f"{FIXED} was told: replied in the forum", self.game,
                                        "product_owner", None)
        self.assertEqual(self.ops(chained), [("mark_signal_told", FIXED)])


if __name__ == "__main__":
    unittest.main()
