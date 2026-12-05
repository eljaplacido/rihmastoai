"""A theme renamed, merged or marked noise by a person (FR-SGA1), signed and in the ledger, and Ask Rihma proposing
each by the theme's words. The game of tests/signal_fixture.py; skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_act_fixture import NOTES, WHO, SquareBase  # noqa: E402

from kernel import signal_sources, signal_theme_edits, signal_themes, signal_view, signals_chat  # noqa: E402


class ThemeEditsTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.connect(NOTES)

    def themes(self) -> dict:
        return {t["key"]: t for t in signal_themes.themes(self.game, self.factory.clock.stamp())}

    def counts(self) -> tuple[int, int]:
        sq = signal_view.square(self.factory, self.game.pid)
        drawn = sum(sum(v) for v in sq["volume"]["series"].values())
        return drawn, sq["flow"]["steps"][0]["count"]

    def test_FR_SGA1_AC_7_a_theme_is_renamed_merged_or_marked_noise_signed(self):
        signal_theme_edits.rename(self.factory, self.game, "area:boats", "Sailing and the dock", **WHO)
        boats = self.themes()["area:boats"]
        self.assertEqual(boats["label"], "Sailing and the dock")
        self.assertIn("area = boats; named by Aino Example", boats["reason"])
        before = self.themes()
        signal_theme_edits.merge(self.factory, self.game, "area:map", "area:boats", **WHO)
        after = self.themes()
        self.assertNotIn("area:map", after)
        merged = after["area:boats"]
        self.assertEqual((merged["open"], merged["total"]),
                         (before["area:boats"]["open"] + before["area:map"]["open"],
                          before["area:boats"]["total"] + before["area:map"]["total"]))
        self.assertTrue(set(before["area:map"]["refs"]) <= set(merged["refs"]))
        self.assertIn("merged in: map (by Aino Example)", merged["reason"])
        drawn, arrived = self.counts()
        out = signal_theme_edits.mark_noise(self.factory, self.game, "area:fishing", **WHO, reason="a test session")
        self.assertEqual(out["signals"], 1)
        self.assertNotIn("area:fishing", self.themes())
        self.assertEqual(self.counts(), (drawn - 1, arrived - 1))          # it leaves volume and flow
        for kind in ("signal_theme_renamed", "signal_theme_merged", "signal_theme_noise"):
            self.assertEqual(self.events(kind)[0]["person"], "Aino Example", kind)
        signal_theme_edits.unmark(self.factory, self.game, "area:fishing", **WHO)
        self.assertIn("area:fishing", self.themes())
        self.assertEqual(self.counts(), (drawn, arrived))

    def test_FR_SGA1_AC_7_a_non_person_a_self_merge_and_a_theme_under_an_open_change_are_refused(self):
        signal_themes.to_change(self.factory, self.game, "area:navigation", **WHO)
        kept = signal_themes.store(self.game)
        ledger = len(self.game.ledger().records())
        refusals = [
            lambda: signal_theme_edits.rename(self.factory, self.game, "area:boats", "Boats", person="agent",
                                              persona="developer"),
            lambda: signal_theme_edits.rename(self.factory, self.game, "area:boats", "B", **WHO),
            lambda: signal_theme_edits.merge(self.factory, self.game, "area:boats", "area:boats", **WHO),
            lambda: signal_theme_edits.merge(self.factory, self.game, "area:navigation", "area:boats", **WHO),
            lambda: signal_theme_edits.merge(self.factory, self.game, "area:nowhere", "area:boats", **WHO),
            lambda: signal_theme_edits.mark_noise(self.factory, self.game, "area:navigation", **WHO, reason="x"),
            lambda: signal_theme_edits.mark_noise(self.factory, self.game, "area:boats", **WHO, reason=" ")]
        for act in refusals:
            with self.assertRaises(signal_sources.SignalRefused):
                act()
        self.assertEqual(signal_themes.store(self.game), kept)              # nothing written
        self.assertEqual(len(self.game.ledger().records()), ledger)
        with self.assertRaisesRegex(signal_sources.SignalRefused, "C-0001 covers Navigation: decide it first"):
            signal_theme_edits.merge(self.factory, self.game, "area:navigation", "area:boats", **WHO)

    def test_FR_SGA1_AC_7_an_edit_whose_theme_is_gone_is_said_no_longer_found(self):
        with signal_sources.updating_json(self.game.path(signal_themes.FILE), {}) as doc:
            doc.setdefault("names", {})["words:old-words"] = {"label": "Old words", "by": "Aino Example"}
        stale = signal_view.square(self.factory, self.game.pid)["stale_edits"]
        self.assertEqual([(s["theme"], s["said"]) for s in stale],
                         [("words:old-words", "renamed by Aino Example: no longer found")])

    def test_FR_SGA1_AC_7_ask_rihma_proposes_a_rename_a_merge_and_a_noise_theme_by_its_words(self):
        def op(q: str) -> list:
            out = signals_chat.answer(self.factory, q, None, "product_owner")
            return [(p["args"]["op"], p["args"].get("theme"), p["args"].get("into") or p["args"].get("label"))
                    for p in (out or {}).get("propose", []) if p.get("action") == "act"]

        self.assertEqual(op("merge boats into map on Lakeside Village"),
                         [("merge_signal_themes", "area:boats", "area:map")])
        self.assertEqual(op("rename the theme boats to Sailing on Lakeside Village"),
                         [("rename_signal_theme", "area:boats", "Sailing")])
        self.assertEqual(op("fishing is not a theme on Lakeside Village"),
                         [("mark_theme_noise", "area:fishing", None)])
        self.assertIsNone(signals_chat.answer(self.factory, "merge the pull request into main", self.game, "developer"))
        signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        held = signals_chat.answer(self.factory, "merge boats into map on Lakeside Village", None, "product_owner")
        self.assertIn("decide it first", held["answer"])

    def test_FR_SGA1_AC_7_a_theme_marked_noise_is_shown_and_counted_again_on_the_square_and_in_ask_rihma(self):
        def ask(q: str) -> dict:
            return signals_chat.answer(self.factory, q, None, "product_owner") or {}

        self.assertNotIn("unmark_theme_noise", [p["args"]["op"] for p in ask(
            "fishing is a theme after all on Lakeside Village").get("propose", []) if p.get("action") == "act"])
        signal_theme_edits.mark_noise(self.factory, self.game, "area:fishing", **WHO, reason="a test session")
        marked = signal_view.square(self.factory, self.game.pid)["noise_themes"]
        self.assertEqual([(m["theme"], m["label"], m["by"], m["why"], m["signals"], m["project"]) for m in marked],
                         [("area:fishing", "Fishing", "Aino Example", "a test session", 1, self.game.pid)])
        self.assertEqual(signal_view.square(self.factory)["noise_themes"][0]["theme"], "area:fishing")   # all products
        out = ask("fishing is a theme after all on Lakeside Village")
        act = [p["args"] for p in out["propose"] if p.get("action") == "act"]
        self.assertEqual([(a["op"], a["theme"]) for a in act], [("unmark_theme_noise", "area:fishing")])
        self.assertEqual(act[0]["call"], {"method": "POST", "path": f"/api/projects/{self.game.pid}/signal-themes/noise",
                                          "body": {"theme": "area:fishing", "undo": True}})
        self.assertIn("marked noise by Aino Example (a test session)", out["answer"])
        self.assertEqual(out["navigate"]["control"], "signal_theme_unnoise")
        count = ask("count the fishing theme again on Lakeside Village")
        self.assertEqual([p["args"]["op"] for p in count["propose"] if p.get("action") == "act"],
                         ["unmark_theme_noise"])
        signal_theme_edits.unmark(self.factory, self.game, "area:fishing", **WHO)
        self.assertEqual(signal_view.square(self.factory, self.game.pid)["noise_themes"], [])
        self.assertEqual(self.events("signal_theme_noise_undone")[0]["person"], "Aino Example")

    def test_FR_SGA1_AC_7_count_it_again_is_on_the_square_and_on_ask_rihma_s_map(self):
        import json

        from kernel import parity
        from kernel.control_pages import CONTROL_PAGES
        from kernel.store import REPO_ROOT

        js = (REPO_ROOT / "cockpit" / "static" / "square_theme_edit.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "signal_theme_unnoise"', js)
        self.assertIn("{ theme: m.theme, undo: true }", js)
        on_map = {c["id"]: c for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        self.assertIn("Count it again", on_map["signal_theme_unnoise"]["label"])
        self.assertEqual(parity.CHAT["signal_theme_unnoise"], ("op", "unmark_theme_noise"))
        self.assertEqual(CONTROL_PAGES["signal_theme_unnoise"], (None, "square"))


if __name__ == "__main__":
    unittest.main()
