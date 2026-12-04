"""FR-STA2: the Board as one board per discipline (a game studio's first), its needs, heartbeats and handbooks.

A game project in a temp folder (tests/discipline_fakes.py): Art/ with its handbook, Audio/, Scripts/, Design/, a
Story/ folder last changed weeks ago, a tasks.json whose items say their discipline and needs, a NEEDS.md and an
UPDATES.md feed. It is scanned as a person scans it, then read as the discipline board. Nothing reaches a network.
"""

from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import discipline_fakes as df  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import (board_more_cards, board_variants, discipline_board, discipline_chat, organic_board,  # noqa: E402
                    project_origin, project_scan)
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
GAME = {"variant": "disciplines", "preset": "game_studio"}


class GameCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.factory.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        project_origin.clear_cache()
        board_more_cards.clear_cache()
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.enterContext(mock.patch.dict(os.environ, {project_scan.SESSIONS_HOME: str(root / "person")}))
        self.p, self.main = df.project(self.factory, root)

    def scanned(self, **variant):
        project_scan.scan(self.p, **DANA)
        board_variants.set_variant(self.factory, self.p, variant or GAME, **DANA)
        return discipline_board.view(self.p)

    def kinds(self, project) -> list[str]:
        return [r["event"]["kind"] for r in project.ledger().records()]

    def lane(self, view, did):
        return next(d for d in view["disciplines"] if d["id"] == did)


class VariantTest(GameCase):
    def test_FR_STA2_AC_1_the_variant_says_whether_it_is_the_platform_default_or_this_projects_own(self):
        got = board_variants.get(self.factory, self.p)
        self.assertEqual((got["variant"], got["scope"], got["scope_said"]),
                         ("standard", "platform", "Every project (platform default)"))
        board_variants.set_variant(self.factory, None, {"variant": "disciplines", "preset": "product_team"},
                                   person="Pia Product", persona="product_owner", scope="platform")
        got = board_variants.get(self.factory, self.p)
        self.assertEqual((got["variant"], got["preset"], got["scope"]), ("disciplines", "product_team", "platform"))
        self.assertEqual([d["id"] for d in got["disciplines"]][:3], ["design", "frontend", "backend"])
        self.assertIn("board_variant_set", self.kinds(factory_project(self.factory)))
        board_variants.set_variant(self.factory, self.p, GAME, **DANA)
        got = board_variants.get(self.factory, self.p)
        self.assertEqual((got["preset"], got["scope"], got["scope_said"]), ("game_studio", "project",
                                                                            "This project only"))
        self.assertEqual(got["platform"]["preset"], "product_team")
        self.assertIn("board_variant_set", self.kinds(self.p))
        board_variants.set_variant(self.factory, self.p, {"inherit": True}, **DANA)
        self.assertEqual(board_variants.get(self.factory, self.p)["scope"], "platform")

    def test_FR_STA2_AC_1_a_variant_is_chosen_by_a_named_person_in_a_persona_that_sets_it(self):
        for person, persona in (("", "developer"), ("agent", "developer"), ("Bo Owner", "business_owner"),
                                ("Sam Stake", "stakeholder")):
            with self.assertRaises(DecisionRefused, msg=persona):
                board_variants.set_variant(self.factory, self.p, GAME, person=person, persona=persona)
        self.assertNotIn("board_variant_set", self.kinds(self.p))
        with self.assertRaises(ValueError):
            board_variants.set_variant(self.factory, self.p, {"variant": "sideways"}, **DANA)

    def test_FR_STA2_AC_1_a_project_adds_and_renames_its_own_disciplines_and_their_folders(self):
        board_variants.set_variant(self.factory, self.p, {**GAME, "disciplines": [
            {"id": "art", "label": "Art and VFX", "folders": ["Art", "VFX"]},
            {"label": "Lighting", "folders": ["Lighting"]}]}, **DANA)
        disc = board_variants.get(self.factory, self.p)["disciplines"]
        art = next(d for d in disc if d["id"] == "art")
        self.assertEqual((art["label"], art["folders"]), ("Art and VFX", ["Art", "VFX"]))
        self.assertEqual(disc[-1]["id"], "lighting")
        with self.assertRaises(ValueError):
            board_variants.set_variant(self.factory, self.p, {**GAME, "disciplines": [
                {"id": "x", "label": "X", "folders": ["../outside"]}]}, **DANA)
        with self.assertRaises(ValueError):
            board_variants.set_variant(self.factory, self.p, {"variant": "disciplines", "preset": "custom"}, **DANA)


class LanesTest(GameCase):
    def test_FR_STA2_AC_2_each_card_goes_to_its_discipline_with_counts_per_column_and_owners(self):
        v = self.scanned()
        self.assertTrue(v["applies"])
        art, eng, design = self.lane(v, "art"), self.lane(v, "engineering"), self.lane(v, "design")
        self.assertEqual((art["counts"]["backlog"], art["owners"]), (1, ["Aino"]))
        self.assertEqual(eng["counts"]["in_progress"], 1)
        self.assertEqual(design["counts"]["review"], 1)                  # "Level design" is design's own word
        self.assertEqual(self.lane(v, "audio")["counts"]["done"], 1)     # a team field says audio
        self.assertEqual(art["cards"][0]["discipline_by"], "its item says so")
        lost = self.lane(v, discipline_board.NOT_SAID)
        self.assertEqual([c["code"] for c in lost["cards"]], ["GAME-5"])

    def test_FR_STA2_AC_2_the_board_groups_by_discipline_and_a_standard_board_says_it_does_not_apply(self):
        project_scan.scan(self.p, **DANA)
        self.assertFalse(discipline_board.view(self.p)["applies"])
        self.assertIn("discipline", organic_board.GROUPS)
        board_variants.set_variant(self.factory, self.p, GAME, **DANA)
        b = organic_board.board(self.p, by="discipline")
        keys = {g.get("key") or g.get("id") or g.get("label") for g in b["groups"]}
        self.assertTrue({"art", "engineering", "not said"} <= keys, keys)

    def test_FR_STA2_AC_2_never_scanned_it_says_so_and_scans_next(self):
        board_variants.set_variant(self.factory, self.p, GAME, **DANA)
        v = discipline_board.view(self.p)
        self.assertEqual((v["scanned"], v["next"]), (False, "scan"))
        self.assertTrue(all(b["state"] == "not_measured" for b in v["heartbeats"]))


class NeedsTest(GameCase):
    def test_FR_STA2_AC_3_needs_between_disciplines_are_open_met_or_late_with_their_source(self):
        needs = self.scanned()["needs"]
        edges = {(n["from"], n["to"], n["kind"]): n for n in needs}
        late = edges[("art", "engineering", "item")]
        self.assertEqual((late["state"], late["due"], late["item"]), ("late", "2026-01-10", "GAME-2"))
        self.assertTrue(late["source"].startswith("tasks.json"), late)
        footsteps = edges[("audio", "design", "needs file")]
        self.assertEqual((footsteps["state"], footsteps["source"], footsteps["since"]),
                         ("open", "NEEDS.md:3", "2026-11-20"))
        self.assertRegex(footsteps["open_said"], r"^open \d+ days?$")
        self.assertEqual(edges[("art", "design", "needs file")]["state"], "met")
        self.assertEqual(edges[("art", "design", "needs file")]["open_said"], "not measured")
        question = edges[("narrative", "design", "question")]
        self.assertEqual((question["state"], question["source"]), ("open", "UPDATES.md:3"))
        self.assertEqual(needs[0]["state"], "late")                       # late first
        self.assertEqual(needs[-1]["state"], "met")

    def test_FR_STA2_AC_3_hyphenated_discipline_names_in_needs_file_are_read(self):
        line = "# Needs\n\n- [ ] Reports needs token from Sign-in by 2026-01-05 (since 2025-12-20)\n"
        df.write(self.main, {"NEEDS.md": line})
        custom = {"variant": "disciplines", "preset": "custom", "disciplines": [
            {"label": "Sign-in", "folders": ["auth"]}, {"label": "Reports", "folders": ["reports"]}]}
        needs = self.scanned(**custom)["needs"]
        self.assertEqual([(n["from"], n["to"], n["state"], n["source"]) for n in needs],
                         [("reports", "sign_in", "late", "NEEDS.md:3")])

    def test_FR_STA2_AC_3_needs_adapt_to_persona_developer_discipline_vs_production_late_first(self):
        self.scanned()
        # Write a non-late need on audio so we can verify developer on audio sees it first, while PO sees late first
        df.write(self.main, {"NEEDS.md": "# Needs\n\n- [ ] Audio needs footsteps from Design (since 2026-11-20)\n"})
        po = discipline_board.view(self.p, persona="product_owner", person="Pia Product")
        self.assertEqual(po["needs_view"]["focus"], "late")
        self.assertEqual(po["needs"][0]["state"], "late")
        # Aino owns Art cards -> Art needs come first and are marked on_mine
        dev_art = discipline_board.view(self.p, persona="developer", person="Aino")
        self.assertEqual(dev_art["needs_view"]["focus"], "mine")
        self.assertIn("art", dev_art["needs_view"]["disciplines"])
        self.assertTrue(dev_art["needs"][0]["on_mine"])
        self.assertIn("art", (dev_art["needs"][0]["from"], dev_art["needs"][0]["to"]))
        # A developer owning Audio (Sam) sees Audio's open need before another discipline's late need
        dev_audio = discipline_board.view(self.p, persona="developer", person="Sam")
        self.assertEqual(dev_audio["needs_view"]["disciplines"], ["audio"])
        self.assertTrue(dev_audio["needs"][0]["on_mine"])
        self.assertIn("audio", (dev_audio["needs"][0]["from"], dev_audio["needs"][0]["to"]))
        # CSS tokens check: every custom property in discipline_board.css must exist in tokens.css
        import re

        root = Path(__file__).resolve().parent.parent / "cockpit" / "static"
        tokens = set(re.findall(r"--[a-z0-9-]+(?=\s*:)", (root / "tokens.css").read_text(encoding="utf-8")))
        used = set(re.findall(r"var\((--[a-z0-9-]+)", (root / "discipline_board.css").read_text(encoding="utf-8")))
        self.assertEqual(used - tokens, set(), f"unknown CSS tokens: {used - tokens}")


class HeartbeatTest(GameCase):
    def test_FR_STA2_AC_4_each_discipline_has_a_heartbeat_or_says_none_was_read(self):
        beats = {b["id"]: b for b in self.scanned()["heartbeats"]}
        self.assertEqual(beats["art"]["state"], "fresh")
        self.assertIn("Art/", beats["art"]["from"])
        self.assertEqual(beats["narrative"]["state"], "stale")           # Story/ and the feed are weeks old
        quiet = beats["production"]
        self.assertEqual((quiet["state"], quiet["said"], quiet["at"]), ("not_measured", "no heartbeat read", None))
        self.assertNotIn(0, [b.get("at") for b in beats.values()])


class HandbookTest(GameCase):
    def test_FR_STA2_AC_5_handbooks_are_found_by_rule_and_a_missing_one_is_a_gap_with_how(self):
        df.write(self.main, {"handbook/audio.md": "# Audio\n"})
        books = {h["id"]: h for h in self.scanned()["handbooks"]}
        self.assertEqual((books["art"]["found"], books["art"]["path"]), (True, "Art/HANDBOOK.md"))
        self.assertEqual(books["audio"]["path"], "handbook/audio.md")
        gap = books["engineering"]
        self.assertEqual((gap["found"], gap["gap"]), (False, True))
        self.assertIn("Scripts/HANDBOOK.md", gap["how"])

    def test_FR_STA2_AC_5_handbook_heading_matching_uses_whole_words_not_substrings(self):
        (self.main / "Art" / "HANDBOOK.md").unlink()
        df.write(self.main, {"HANDBOOK.md": "# Getting Started\n\n## Build loops\n\n## Design & Balance\n"})
        custom = {"variant": "disciplines", "preset": "custom", "disciplines": [
            {"id": "art", "label": "Art", "folders": ["Art"]},
            {"id": "ops", "label": "Ops", "folders": ["Ops"]},
            {"id": "design", "label": "Design", "folders": ["Design"]},
        ]}
        books = {h["id"]: h for h in self.scanned(**custom)["handbooks"]}
        self.assertFalse(books["art"]["found"], books["art"])
        self.assertFalse(books["ops"]["found"], books["ops"])
        self.assertEqual((books["design"]["found"], books["design"]["path"], books["design"]["line"]),
                         (True, "HANDBOOK.md", 5))


class ChatTest(GameCase):
    def test_FR_STA2_AC_6_ask_rihma_proposes_the_variant_signed_for_this_project_or_every_project(self):
        out = discipline_chat.answer(self.factory, "switch this project to the game studio board", self.p,
                                     "developer")
        call = out["propose"][0]["args"]["call"]
        self.assertEqual((call["method"], call["path"]), ("PUT", f"/api/projects/{self.p.pid}/board/variant"))
        self.assertEqual((call["body"]["variant"], call["body"]["preset"], call["body"]["scope"]),
                         ("disciplines", "game_studio", "project"))
        self.assertIn("this project only", out["answer"])
        out = discipline_chat.answer(self.factory, "use discipline boards for every project", None, "it")
        call = out["propose"][0]["args"]["call"]
        self.assertEqual((call["method"], call["path"], call["body"]["variant"]),
                         ("PUT", "/api/board/variant", "disciplines"))
        out = discipline_chat.answer(self.factory, "switch this project to the game studio board", self.p,
                                     "stakeholder")
        self.assertEqual(out["propose"], [])
        self.assertIn("not a stakeholder", out["answer"])

    def test_FR_STA2_AC_6_questions_are_answered_from_the_discipline_board_with_next_steps(self):
        self.scanned()
        out = ask(self.factory, "what does art need from engineering?", persona="product_owner",
                  project_id=self.p.pid, model=None)
        self.assertIn("late", out["answer"])
        self.assertIn("tasks.json", out["answer"])
        self.assertIn("nudge Engineering", out["answer"])
        out = discipline_chat.answer(self.factory, "which discipline has gone quiet?", self.p, "developer")
        self.assertIn("Narrative", out["answer"])
        self.assertIn("No heartbeat read (not measured, not quiet)", out["answer"])
        self.assertEqual(out["navigate"]["control"], "board_heartbeats")
        self.assertEqual(out["propose"][0]["args"]["op"], "scan_project")      # stale: scan again
        out = discipline_chat.answer(self.factory, "where is the audio handbook?", self.p, "developer")
        self.assertIn("Audio/HANDBOOK.md", out["answer"])

    def test_FR_STA2_AC_6_on_a_standard_board_it_offers_the_switch_first(self):
        project_scan.scan(self.p, **DANA)
        out = discipline_chat.answer(self.factory, "show the discipline boards", self.p, "developer")
        self.assertIn("standard one", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "set_board_variant")

    def test_FR_STA2_AC_6_ask_rihma_does_not_steal_general_how_waiting_or_approval_questions(self):
        self.scanned()
        for q in ("how does rihmasto work?", "how does deploy work?", "what is waiting on me?",
                  "what needs approval from IT?", "what does this project need from me?"):
            self.assertIsNone(discipline_chat.answer(self.factory, q, self.p, "developer"), q)
            full = ask(self.factory, q, persona="developer", project_id=self.p.pid, model=None)
            self.assertNotIn("board_handbooks", full.get("matches") or [], q)
            self.assertNotIn("board_needs", full.get("matches") or [], q)
        for q, ctrl in (("how does art work?", "board_handbooks"),
                        ("how does the design team work?", "board_handbooks"),
                        ("what is waiting on engineering?", "board_needs"),
                        ("which needs are late?", "board_needs")):
            got = discipline_chat.answer(self.factory, q, self.p, "developer")
            self.assertIsNotNone(got, q)
            self.assertEqual(got["navigate"]["control"], ctrl, q)


if __name__ == "__main__":
    import unittest

    unittest.main()
