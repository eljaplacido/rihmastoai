"""The Square's sources on IT's Connected vs needed (FR-CNX1-AC-8, FR-CNX1-AC-9): a source a person connected to hear
a project's users is listed with who connected it, where it is kept (names only, never a value), a Test that reads it
now and a Disconnect that stops collecting it, both in the ledger; a place found that needs IT first is listed as
waiting, with why and the steps. Ask Rihma answers the same. Skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_tools_base import IT, WHO, ToolsCase  # noqa: E402

from kernel import connect_actions, connect_view, signal_sources, signals_chat  # noqa: E402


def signal_items(view: dict) -> dict[str, dict]:
    return {x["id"]: x for x in view["items"] if x["kind"] == "signal"}


class ConnectSignalsTest(ToolsCase):
    def test_FR_CNX1_AC_8_connected_square_sources_are_listed_with_who_connected_them_test_and_stop(self) -> None:
        self.connect("file:docs/evidence/reports.jsonl")
        sid = f"signal:{self.game.pid}:SS-1"
        mine = signal_items(connect_view.project(self.game, "it"))
        x = mine[sid]
        self.assertEqual((x["state"], x["direction"], x["projects"]), ("on", "in", [self.game.pid]))
        self.assertEqual(x["written"]["by"], "Aino Example")
        self.assertIn("signal_sources.json SS-1", x["kept_in"])
        self.assertEqual(x["disconnect"]["label"], "Stop collecting")
        self.assertIn(sid, signal_items(connect_view.platform(self.factory, "it")))
        self.assertIn("Feedback sources (the Square)", connect_view.platform(self.factory, "it")["kinds"].values())
        out = connect_actions.test(self.factory, sid, **IT, project=self.game)
        self.assertTrue(out["ok"], out)
        self.assertIn("signals read", out["why"])
        read = self.game.ledger().of_kind("signal_source_read")
        self.assertEqual(read[-1]["event"]["payload"].get("via"), "test")
        gone = connect_actions.disconnect(self.factory, sid, **IT, project=self.game, reason="moving to the tracker")
        self.assertIn("Stopped collecting", gone["said"])
        self.assertEqual(signal_sources.get(self.game, "SS-1")["state"], "stopped")
        self.assertTrue(self.game.ledger().of_kind("signal_source_stopped"))
        after = signal_items(connect_view.project(self.game, "it"))[sid]
        self.assertEqual(after["state"], "off")
        self.assertIn("why_not", after["disconnect"])

    def test_FR_CNX1_AC_9_a_source_that_needs_IT_is_listed_as_waiting_with_why(self) -> None:
        mine = signal_items(connect_view.project(self.game, "it"))
        waiting = {x["find"]: x for x in mine.values() if x["state"] == "waiting"}
        self.assertIn("telegram", waiting)
        self.assertIn("form", waiting)
        self.assertIn("IT", waiting["telegram"]["why"])
        self.assertTrue(waiting["form"]["missing"])
        self.assertIsNone(waiting["telegram"]["test"]["how"])

    def test_FR_CNX1_AC_8_ask_rihma_says_which_feedback_sources_are_connected(self) -> None:
        self.connect("file:docs/evidence/reports.jsonl")
        out = signals_chat.answer(self.factory, "which feedback sources are connected for Lakeside Village?", None,
                                  "it")
        self.assertIn("1 collected", out["answer"])
        self.assertIn("connected by Aino Example", out["answer"])
        ops = [p["args"]["op"] for p in out["propose"] if p.get("action") != "open"]
        self.assertEqual(ops, ["test_connection"])
        self.assertEqual(WHO["person"], "Aino Example")


if __name__ == "__main__":
    unittest.main()
