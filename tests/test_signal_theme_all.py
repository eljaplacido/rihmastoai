"""Every open theme made a change in one signed batch, and new signals joining the open change made from their theme
(FR-SGA1). The game of tests/signal_fixture.py, whose reports file gains a report after a change was made; skipped
when git is not installed."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402
from signal_act_fixture import NOTES, WHO, SquareBase  # noqa: E402

from kernel import signal_detect, signal_found, signal_sources, signal_theme_all, signal_themes  # noqa: E402
from kernel import signals_chat  # noqa: E402
from kernel.canon import Canon  # noqa: E402


class AllThemesTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.connect(NOTES)

    def test_FR_SGA1_AC_5_every_open_theme_is_made_a_change_in_one_signed_batch(self):
        first = signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        out = signal_theme_all.to_changes(self.factory, self.game, **WHO)
        self.assertEqual(sorted(m["theme"] for m in out["made"]), ["area:fishing", "area:map", "area:navigation"])
        self.assertEqual(out["skipped"], [])
        cards = {m["card"] for m in out["made"]}
        self.assertNotIn(first["card"], cards)
        batch = self.events("signal_themes_changed_all")
        self.assertEqual((batch[0]["made"], batch[0]["person"]), (3, "Aino Example"))
        again = signal_theme_all.to_changes(self.factory, self.game, **WHO)
        self.assertEqual(again["made"], [])                                    # nothing left to make
        named = signal_theme_all.to_changes(self.factory, self.game, **WHO, keys=["area:boats", "area:nowhere"])
        self.assertEqual([s["theme"] for s in named["skipped"]], ["area:boats", "area:nowhere"])
        self.assertIn("covers this theme already", named["skipped"][0]["why"])
        with self.assertRaises(signal_sources.SignalRefused):
            signal_theme_all.to_changes(self.factory, self.game, person="agent", persona="developer")

    def test_FR_SGA1_AC_5_ask_rihma_proposes_changes_from_all_the_open_themes_or_says_none_is_left(self):
        out = signals_chat.answer(self.factory, "make changes from all the themes of Lakeside Village", None,
                                  "product_owner")
        self.assertEqual([p["args"]["op"] for p in out["propose"]], ["themes_to_changes"])
        self.assertIn("4 themes of Lakeside Village have no open change", out["answer"])
        self.assertEqual(out["navigate"]["control"], "signal_themes_all")
        signal_theme_all.to_changes(self.factory, self.game, **WHO)
        none = signals_chat.answer(self.factory, "make changes from all the themes of Lakeside Village", None,
                                   "product_owner")
        self.assertEqual([p.get("action") for p in none["propose"]], ["open"])
        self.assertIn("No theme of Lakeside Village is left without a change", none["answer"])


class JoinTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.repo = self.tmp / "sig-repo-lakeside-village"

    def report(self, rid: str, text: str) -> None:
        """A new report in the game's reports file, committed on main, then read again."""
        path = self.repo / "docs" / "evidence" / "reports.jsonl"
        row = {"id": rid, "rev": 1, "summary": text, "kind": "bug", "area": "boats", "found_at": "2026-11-23",
               "found_by": "player", "status": "open"}
        path.write_text(path.read_text(encoding="utf-8") + json.dumps(row) + "\n", encoding="utf-8")
        signal_fixture.git(self.repo, "add", "-A")
        signal_fixture.git(self.repo, "commit", "-q", "-m", f"report {rid}", when="2026-11-23T09:00:00+00:00")
        signal_fixture.git(self.game.path("repo.git"), "fetch", "-q", str(self.repo),   # as a sync fetches it
                           "+main:refs/remotes/upstream/main")
        signal_detect.clear()
        signal_found.forget()

    def test_FR_SGA1_AC_6_a_new_signal_joins_the_open_change_of_its_theme_and_is_ledgered(self):
        made = signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        self.report("r5.oar-lost", "The oar falls into the lake")
        read = signal_sources.read(self.factory, self.game, "SS-1", **WHO)
        self.assertEqual([j["refs"] for j in read["joined"]], [["SS-1:r5.oar-lost"]])
        card = Canon(self.game).get_card(made["card"])
        self.assertIn("SS-1:r5.oar-lost", card["payload"]["signals"])
        boats = next(t for t in signal_themes.themes(self.game, self.factory.clock.stamp()) if t["key"] == "area:boats")
        self.assertIn("SS-1:r5.oar-lost", boats["change"]["refs"])
        self.assertEqual(boats["change"]["joined"], 1)
        joined = self.events("signal_joined_change")
        self.assertEqual((joined[0]["card"], joined[0]["refs"], joined[0]["person"]),
                         (made["card"], ["SS-1:r5.oar-lost"], "Aino Example"))
        self.assertEqual(signal_sources.read(self.factory, self.game, "SS-1", **WHO)["joined"], [])   # once

    def test_FR_SGA1_AC_6_a_decided_change_takes_no_new_signal(self):
        made = signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        Canon(self.game).decide(made["card"], "accept", person="Pia Owner", persona="product_owner", reason="ok")
        self.report("r6.sail-torn", "The sail is torn")
        self.assertEqual(signal_sources.read(self.factory, self.game, "SS-1", **WHO)["joined"], [])
        card = Canon(self.game).get_card(made["card"])
        self.assertNotIn("SS-1:r6.sail-torn", card["payload"]["signals"])
        boats = next(t for t in signal_themes.themes(self.game, self.factory.clock.stamp()) if t["key"] == "area:boats")
        self.assertGreaterEqual(boats["open"], 1)                              # left to act on, on the theme
        self.assertEqual(self.events("signal_joined_change"), [])


if __name__ == "__main__":
    unittest.main()
