"""A tester's verdict on a fix, per build, on Try it (FR-SGA1): it works now, or it is still broken in their words (a
new end-user change), signed; and "what happened to my report?" from a tester answered from their own Try it
reports, while "my feedback" stays Rihmasto's feedback loop. The game of tests/signal_fixture.py; skipped when git
is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_act_fixture import TESTER, SquareBase  # noqa: E402

from kernel import feedback_loop_chat, signal_sources, signal_try, signal_try_verdict, signal_view  # noqa: E402
from kernel import signals_chat  # noqa: E402
from kernel.canon import Canon  # noqa: E402

FIXED = "SS-1:r1.boat-sinks"
OPEN = "SS-1:r3.dock-rope"


class VerdictTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.card = self.tryit("The map is too dark at dusk", decide=True)
        self.mine = f"tryit:{self.card}"

    def said_back(self) -> int:
        steps = signal_view.square(self.factory, self.game.pid)["flow"]["steps"]
        return next(s["count"] for s in steps if s["id"] == "told")

    def test_FR_SGA1_AC_8_a_tester_confirms_or_reopens_a_fix_in_the_build_it_was_fixed_in_signed(self):
        v = signal_try.view(self.factory, self.game, "main", TESTER["person"])
        tested = {i["ref"] for g in v["test_this"] for i in g["items"]}
        self.assertEqual(tested, {FIXED, self.mine})
        with self.assertRaises(signal_sources.SignalRefused):          # not fixed in this build
            signal_try_verdict.confirm(self.factory, self.game, OPEN, build="main", **TESTER)
        with self.assertRaises(signal_sources.SignalRefused):          # no such build
            signal_try_verdict.confirm(self.factory, self.game, FIXED, build="release-9", **TESTER)
        before = self.said_back()
        signal_try_verdict.confirm(self.factory, self.game, FIXED, build="main", **TESTER)
        with self.assertRaises(signal_sources.SignalRefused):          # a reopen is said in words
            signal_try_verdict.reopen(self.factory, self.game, self.mine, build="main", **TESTER, words=" ")
        out = signal_try_verdict.reopen(self.factory, self.game, self.mine, build="main", **TESTER,
                                        words="still too dark at dusk on the pier")
        card = Canon(self.game).get_card(out["card"])
        self.assertIn(f"[reopens {self.mine} in main] still too dark", card["body"])
        self.assertEqual((card["payload"]["source"], card["payload"]["reopens"], card["payload"]["build"]),
                         ("end_user", self.mine, "main"))
        v = signal_try.view(self.factory, self.game, "main", TESTER["person"])
        verdicts = {i["ref"]: (i["verdict"] or {}).get("verdict") for g in v["test_this"] for i in g["items"]}
        self.assertEqual(verdicts, {FIXED: "confirmed", self.mine: "reopened"})
        self.assertEqual((v["confirmed"], v["reopened"]), (1, 1))
        yours = next(r for r in v["yours"] if r["ref"] == self.mine)
        self.assertEqual(yours["verdict"]["card"], out["card"])
        self.assertEqual(self.events("try_fix_confirmed")[0]["person"], "Tess Tester")
        self.assertEqual(self.events("try_fix_reopened")[0]["card"], out["card"])
        told = next(s for s in signal_view.trace(self.factory, self.game, FIXED)["loop"] if s["id"] == "told")
        self.assertEqual(told["state"], "not_measured")      # a tester's verdict on a player's report tells nobody
        mine = next(s for s in signal_view.trace(self.factory, self.game, self.mine)["loop"] if s["id"] == "told")
        self.assertEqual(mine["state"], "ok")                 # the reporter's own verdict on their own report
        self.assertIn("Tess Tester said it is still broken in main", mine["said"])
        self.assertEqual(self.said_back(), before)          # Said back counts only what told the reporter

    def test_FR_SGA1_AC_3_a_verdict_by_someone_other_than_the_reporter_does_not_tell_the_reporter(self):
        other = f"tryit:{self.tryit('The anchor floats', decide=True, person='Pat Player')}"
        signal_try_verdict.confirm(self.factory, self.game, other, build="main", **TESTER)
        told = next(s for s in signal_view.trace(self.factory, self.game, other)["loop"] if s["id"] == "told")
        self.assertNotEqual(told["state"], "ok")
        self.assertNotIn("confirmed the fix", told["said"])
        signal_try_verdict.confirm(self.factory, self.game, self.mine, build="main", **TESTER)
        mine = next(s for s in signal_view.trace(self.factory, self.game, self.mine)["loop"] if s["id"] == "told")
        self.assertEqual((mine["state"], mine["said"]), ("ok", "Tess Tester confirmed the fix in main"))

    def test_FR_SGA1_AC_9_my_report_from_a_tester_is_their_own_try_it_reports_my_feedback_stays_rihmasto_s(self):
        out = feedback_loop_chat.answer(self.factory, "what happened to my report?", self.game, "end_user",
                                        TESTER["person"])
        self.assertIn("Your 1 report filed on Try it", out["answer"])
        self.assertIn(self.mine, out["answer"])
        self.assertEqual([(p["args"]["op"], p["args"]["signal"], p["args"]["build"]) for p in out["propose"]],
                         [("try_confirm", self.mine, "main")])
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.game.pid}/try")
        feedback = feedback_loop_chat.answer(self.factory, "what happened to my feedback?", self.game, "end_user",
                                             TESTER["person"])
        self.assertEqual(feedback["navigate"]["route"], "#/feedback")
        other = feedback_loop_chat.answer(self.factory, "what happened to my report?", self.game, "end_user",
                                          "Nobody Here")
        self.assertNotIn("filed on Try it", other["answer"])
        from kernel import assistant

        asked = assistant.ask(self.factory, "What happened to my report?", persona="end_user",
                              project_id=self.game.pid, person=TESTER["person"])
        self.assertIn("filed on Try it", asked["answer"])                 # the whole of Ask Rihma takes it there

    def test_FR_SGA1_AC_8_ask_rihma_proposes_works_now_and_still_broken_in_the_tester_s_words(self):
        works = signals_chat.answer(self.factory, f"{FIXED} works now", self.game, "end_user")
        self.assertEqual([(p["args"]["op"], p["args"]["build"], p["args"]["verdict"]) for p in works["propose"]],
                         [("try_confirm", "main", "confirm")])
        broken = signals_chat.answer(self.factory, f"{self.mine} is still broken in main: the pier is dark", self.game,
                                     "end_user")
        self.assertEqual([(p["args"]["op"], p["args"]["words"]) for p in broken["propose"]],
                         [("try_reopen", "the pier is dark")])
        nothing = signals_chat.answer(self.factory, f"{OPEN} works now", self.game, "end_user")
        self.assertIn("was not fixed in any build here yet", nothing["answer"])
        self.assertEqual([p.get("action") for p in nothing["propose"]], ["open"])


if __name__ == "__main__":
    unittest.main()
