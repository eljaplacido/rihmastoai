"""A board kept outside git: its data model, its export imported as Board cards (FR-STA1-AC-18), its link
(FR-XBD1-AC-1), the plan that keeps it in step (FR-XBD1-AC-3) and a board only an agent reaches (FR-XBD1-AC-5).

Every name, address and item is invented here; nothing reaches a network (an imported export and an agent's report
are the only reads of the board).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import (board_link, board_model, board_sync, external_board, external_board_agent,  # noqa: E402
                    external_board_chat, organic_board, project_scan)
from kernel import external_board_sync as diff  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

DEV = {"person": "Dana Example", "persona": "developer"}
SKILL = """# Studio board

The studio board at https://boards.example.com/studio/board-1 is the status master: never keep a parallel status.

| collection | fields |
|---|---|
| epics | id, title, stage, owner |
| items | code, title, status, owner, epic |

- items status: refine | todo | doing | playtest | shipped
- Epic stages: need -> validation -> defined -> ready -> delivery -> delivered

Item codes look like GAME-12.
"""
EXPORT = [{"id": "101", "code": "GAME-1", "title": "Hero walk cycle", "status": "doing", "owner": "Aino"},
          {"id": "102", "code": "GAME-2", "title": "Jump sound", "status": "shipped"},
          {"id": "103", "title": "Boss arena lighting", "status": "playtest"},
          {"id": "104", "title": "Port to handheld", "status": "parked"}]
CSV = "Title,Status,Owner,Code\nHero walk cycle,doing,Aino,GAME-1\nPause menu,todo,Uma,GAME-5\n"


def scan_with_board(project, cards=None):
    """A scan kept with the board named in a skill (its data model read as the scan reads it) and these cards."""
    model = board_model.read(SKILL)
    board = {"url": "https://boards.example.com/studio/board-1", "tracker": "a Claude artifact",
             "path": ".claude/skills/studio/SKILL.md", "line": 3, "collections": ["epics", "items"], "model": model}
    doc = bf.scan_doc(project, cards if cards is not None else [])
    doc["structure"]["boards"] = [board]
    from kernel.store import write_json

    write_json(project.path("scans", f"{doc['id']}.json"), doc)
    return doc


class ModelTest(FactoryTestCase):
    def test_FR_STA1_AC_18_the_boards_data_model_is_read_from_the_skill_that_names_it(self):
        m = board_model.read(SKILL)
        self.assertEqual({c["name"]: c["fields"] for c in m["collections"]},
                         {"epics": ["id", "title", "stage", "owner"],
                          "items": ["code", "title", "status", "owner", "epic"]})
        self.assertEqual(m["statuses"]["items"], ["refine", "todo", "doing", "playtest", "shipped"])
        self.assertEqual(m["stages"][:3], ["need", "validation", "defined"])
        self.assertEqual((m["code_pattern"], m["status_master"]), (r"GAME-\d+", True))
        self.assertEqual(board_model.column_for("shipped", m)["column"], "done")         # the last word
        self.assertEqual(board_model.column_for("playtest", m)["column"], "review")       # a test word
        unknown = board_model.column_for("parked", m)
        self.assertEqual((unknown["column"], unknown["by"]), ("backlog", "unknown"))
        self.assertIn("not a word the Board knows", unknown["said"])
        self.assertEqual(board_model.read("nothing here")["collections"], [])             # never invented

    def test_FR_STA1_AC_18_a_scan_keeps_the_model_beside_the_board_it_found(self):
        bf.stand_in(self)
        project_scan.scan(self.p, home=self.home, **DEV)
        boards = project_scan.latest(self.p)["structure"]["boards"]
        self.assertTrue(boards and "model" in boards[0], boards)


class ImportTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        scan_with_board(self.p, [bf.card()])

    def test_FR_STA1_AC_18_a_json_export_becomes_board_cards_with_their_own_words(self):
        out = external_board.import_export(self.p, json.dumps(EXPORT), "json", **DEV)
        self.assertEqual((out["imported"], out["unknown"]), (4, ["parked"]))
        self.assertIn("parked are words the Board does not know, so Backlog until mapped", out["said"])
        cards = {c["title"]: c for c in external_board.cards(self.p, self.factory.clock.now())}
        self.assertEqual((cards["Hero walk cycle"]["column"], cards["Hero walk cycle"]["status"]),
                         ("in_progress", "doing"))
        self.assertEqual(cards["Jump sound"]["column"], "done")
        self.assertEqual(cards["Boss arena lighting"]["column"], "review")
        self.assertEqual(cards["Port to handheld"]["column"], "backlog")
        self.assertEqual(cards["Hero walk cycle"]["source"]["kind"], "external_board")
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["count"]), ("external_board_imported", 4))
        board = organic_board.board(self.p)
        self.assertIn("Hero walk cycle", [c["title"] for c in board["cards"]])        # on the Board

    def test_FR_STA1_AC_18_unscanned_project_board_still_shows_external_cards_groups_and_counts(self):
        unscanned = self.new(title="Unscanned Studio")
        external_board.import_export(unscanned, json.dumps(EXPORT), "json", **DEV)
        board = organic_board.board(unscanned)
        self.assertFalse(board["scanned"])
        self.assertEqual(len(board["cards"]), 4)
        self.assertIn("Hero walk cycle", [c["title"] for c in board["cards"]])
        self.assertTrue(board["groups"])
        self.assertEqual(sum(board["counts"].values()), 4)

    def test_FR_STA1_AC_18_a_csv_export_with_a_header_row_is_imported_too(self):
        out = external_board.import_export(self.p, CSV, "csv", **DEV)
        self.assertEqual(out["imported"], 2)
        view = external_board.view(self.p)
        self.assertEqual((view["last_import"]["format"], view["last_import"]["count"]), ("csv", 2))
        self.assertIn("never a parallel status", view["status_master"])
        with self.assertRaises(ValueError):
            external_board.import_export(self.p, "just words", "csv", **DEV)

    def test_FR_STA1_AC_18_import_without_a_person_is_refused_and_keeps_nothing(self):
        with self.assertRaises(DecisionRefused):
            external_board.import_export(self.p, json.dumps(EXPORT), "json", person="agent", persona="developer")
        self.assertIsNone(external_board.snapshot(self.p))

    def test_FR_STA1_AC_18_ask_rihma_answers_what_is_on_the_board_and_its_model(self):
        out = external_board_chat.answer(self.factory, "what is the board's data model?", self.p, "developer")
        self.assertIn("playtest", out["answer"])
        external_board.import_export(self.p, json.dumps(EXPORT), "json", **DEV)
        out = ask(self.factory, "what's on the external board?", persona="developer", project_id=self.p.pid,
                  model=None)
        self.assertIn("Hero walk cycle", out["answer"])
        out = external_board_chat.answer(self.factory, "import the board export " + json.dumps(EXPORT[:1]), self.p,
                                         "developer")
        self.assertEqual(out["propose"][0]["args"]["op"], "import_external_board")


class LinkTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")

    def test_FR_XBD1_AC_1_a_link_is_signed_and_its_token_is_named_never_kept(self):
        got = board_link.set_link(self.p, {"kind": "jira", "address": "https://studio.example.net/browse/GAME",
                                           "token_env": "STUDIO_JIRA_TOKEN", "status_map": {"Playtest": "review"}},
                                  **DEV)
        self.assertEqual((got["linked"], got["token_env"], got["status_map_scope"]),
                         (True, "STUDIO_JIRA_TOKEN", "this project only"))
        self.assertEqual(got["token"], {"name": "STUDIO_JIRA_TOKEN", "set": False, "from": "this project"})
        with mock.patch.dict(os.environ, {"STUDIO_JIRA_TOKEN": "s3cr3t-value"}):
            self.assertTrue(board_link.get(self.p)["token"]["set"])
            self.assertNotIn("s3cr3t-value", json.dumps(board_link.get(self.p)))
        self.assertNotIn("s3cr3t-value", self.p.path(board_link.FILE).read_text(encoding="utf-8"))
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["token_env"]), ("board_linked", "STUDIO_JIRA_TOKEN"))
        for bad in ({"token_env": "ghp_abc123secret"}, {"address": "https://me:pw@studio.example.net/browse/GAME"},
                    {"address": "https://studio.example.net/browse/GAME?token=abc"}):
            with self.assertRaises(board_link.LinkRefused, msg=bad):
                board_link.set_link(self.p, {"kind": "jira", "address": "https://studio.example.net/browse/GAME",
                                             **bad}, **DEV)
        with self.assertRaises(DecisionRefused):
            board_link.set_link(self.p, {"kind": "agent", "address": "x"}, person="Sam Stake", persona="stakeholder")
        board_link.unset(self.p, **DEV)
        self.assertEqual(self.p.ledger().records()[-1]["event"]["kind"], "board_unlinked")

    def test_FR_XBD1_AC_1_the_platform_wide_map_applies_until_a_project_has_its_own(self):
        board_link.set_defaults(self.factory, {"status_map": {"shipped": "done"},
                                               "credentials": {"linear": "env:STUDIO_LINEAR"}}, **DEV)
        self.assertEqual(factory_project(self.factory).ledger().records()[-1]["event"]["kind"],
                         "board_link_defaults_set")
        board_link.set_link(self.p, {"kind": "linear", "address": "GAME"}, **DEV)
        got = board_link.get(self.p)
        self.assertEqual((got["status_map"], got["status_map_scope"]), ({"shipped": "done"},
                                                                         "every project (platform-wide)"))
        self.assertEqual(got["token"]["from"], "every project (platform-wide)")
        with self.assertRaises(board_link.LinkRefused):
            board_link.set_defaults(self.factory, {"credentials": {"linear": "lin_api_value"}}, **DEV)

    def test_FR_XBD1_AC_1_a_board_the_scan_found_named_is_suggested(self):
        scan_with_board(self.p)
        got = board_link.get(self.p)
        self.assertEqual((got["suggested"]["address"], got["suggested"]["kind"]),
                         ("https://boards.example.com/studio/board-1", "agent"))


class PlanTest(FactoryTestCase):
    def test_FR_XBD1_AC_3_deltas_are_matched_by_link_code_or_title_and_a_conflict_is_never_overwritten(self):
        theirs = [{"id": "1", "code": "GAME-1", "title": "x", "column": "backlog", "status": "todo"},
                  {"id": "2", "title": "Jump  Sound!", "column": "done", "status": "shipped"},
                  {"id": "3", "title": "Linked by hand", "column": "review", "status": "playtest"},
                  {"id": "4", "title": "Only theirs", "column": "backlog", "status": "todo"},
                  {"id": "5", "code": "GAME-9", "title": "Both moved", "column": "review", "status": "playtest"}]
        ours = [{"id": "c1", "code": "GAME-1", "title": "Hero walk", "column": "in_progress"},
                {"id": "c2", "title": "jump sound", "column": "in_progress"},
                {"id": "c3", "title": "Something else", "column": "review"},
                {"id": "c4", "title": "Ours alone", "column": "backlog"},
                {"id": "c9", "code": "GAME-9", "title": "Both moved", "column": "done"}]
        state = {"mapping": {"3": "c3"}, "synced": {"5": {"ours": "in_progress", "theirs": "in_progress"}}}
        deltas = diff.plan(theirs, ours, state, direction="both", status_map={}, vocab=["todo", "doing",
                                                                                         "playtest", "shipped"])
        by = {(d["kind"], d.get("external_id") or d.get("card")): d for d in deltas}
        self.assertEqual(by[("push", "1")]["matched_by"], "code")
        self.assertEqual((by[("push", "1")]["to_word"], by[("push", "1")]["ticked"]), ("doing", True))
        self.assertEqual(by[("pull", "2")]["matched_by"], "title")
        self.assertNotIn(("push", "3"), by)                                # linked by hand, already in step
        self.assertIn(("only_theirs", "4"), by)
        self.assertIn(("create", "c4"), by)
        self.assertFalse(by[("conflict", "5")]["ticked"])
        held = diff.plan(theirs, ours, state, direction="pull", status_map={})
        self.assertTrue(all(not d["ticked"] and d["held"] == "the link only pulls" for d in held
                            if d["kind"] in ("push", "create")))

    def test_FR_XBD1_AC_3_never_read_is_not_measured_never_in_step(self):
        p = self.new(title="Lantern Keeper")
        got = board_sync.plan(p)
        self.assertEqual((got["in_step"], got["drift"], got["next"]), (None, None, "link"))
        board_link.set_link(p, {"kind": "agent", "address": "https://boards.example.com/studio/board-1"}, **DEV)
        got = board_sync.plan(p)
        self.assertEqual((got["in_step"], got["next"]), (None, "pull"))
        self.assertIn("not measured", got["why"])


class AgentTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        scan_with_board(self.p, [bf.card(code="GAME-1", title="Hero walk cycle", column="in_progress"),
                                 bf.card("own-2", code="GAME-7", title="Save slots", column="backlog")])
        board_link.set_link(self.p, {"kind": "agent", "address": "https://boards.example.com/studio/board-1"}, **DEV)

    def test_FR_XBD1_AC_5_an_agent_reports_the_board_a_person_pushes_and_the_agent_carries_it(self):
        out = external_board_agent.report(self.p, json.dumps([{"id": "101", "code": "GAME-1",
                                                               "title": "Hero walk cycle", "status": "todo"}]),
                                          [], agent="claude-code", **DEV)
        self.assertEqual((out["items"], out["plan"]["in_step"]), (1, False))
        plan = board_sync.plan(self.p)
        ids = [d["id"] for d in plan["deltas"] if d["ticked"]]
        self.assertEqual(sorted(d["kind"] for d in plan["deltas"] if d["ticked"]), ["create", "push"])
        got = board_sync.apply(self.p, ids, **DEV)
        self.assertEqual(len(got["queued"]), 2)
        self.assertEqual(board_sync.plan(self.p)["outbox"], 2)
        box = external_board_agent.outbox(self.p)
        self.assertEqual(len(box["queued"]), 2)
        self.assertIn("rihma_board_report", box["how"])
        push = next(c for c in box["queued"] if c["op"] == "status")
        self.assertEqual((push["external_id"], push["to_word"]), ("101", "doing"))
        done = external_board_agent.report(self.p, [{"id": "101", "code": "GAME-1", "title": "Hero walk cycle",
                                                     "status": "doing"}], [push["delta"]], agent="claude-code", **DEV)
        self.assertEqual(done["waiting"], 1)
        kinds = [r["event"]["kind"] for r in self.p.ledger().records()]
        self.assertIn("board_sync_queued", kinds)
        self.assertEqual(kinds.count("board_sync_reported"), 2)

    def test_FR_XBD1_AC_5_a_report_for_a_board_that_is_not_an_agents_is_refused(self):
        board_link.set_link(self.p, {"kind": "linear", "address": "GAME"}, **DEV)
        with self.assertRaises(ValueError):
            external_board_agent.report(self.p, [], [], agent="claude-code", **DEV)


if __name__ == "__main__":
    import unittest

    unittest.main()
