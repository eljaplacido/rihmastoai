"""The questions a project's work waits on, and its updates feed (FR-STA1-AC-16, FR-STA1-AC-22).

A project's own QUESTIONS.md (a table with a Waiting on column), questions.jsonl, a board export JSON holding
questions and updates, UPDATES.md and updates/2026-12-01.md are read by the scan where they are; every question
says whom it waits on (a person, a persona, a coding agent, or "not said"), answered ones are never open, the Board
groups them, and Ask Rihma answers from the last scan with next steps. Every name here is invented.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import board_talk_chat, organic_board, project_scan, work_talk  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
QUESTIONS_MD = """# Open questions

| Id | Question | Waiting on | Status | Asked |
|----|----------|------------|--------|-------|
| Q-1 | Which payment provider do we use for S1-3? | Mira | open | 2026-11-20 |
| Q-2 | Should reports be monthly or weekly? | product owner | open | 2026-11-25 |
| Q-3 | Is the export format CSV? | Olli | answered | 2026-11-10 |
| Q-4 | Can the agent split the import endpoint? | Claude Code | open | 2026-11-28 |

- [ ] Who signs off the login copy?
- [x] Do we keep the old login page? waiting on Mira
"""
QUESTIONS_JSONL = "\n".join(json.dumps(r) for r in [
    {"id": "QJ-1", "question": "Does the device token expire after 30 days?", "to": "codex", "asked_at": "2026-11-29"},
    {"id": "QJ-2", "question": "Is the audit log kept for a year?", "status": "resolved", "owner": "Mira"},
]) + "\n"
EXPORT = {"items": [{"code": "S1-9", "title": "Exported card", "status": "todo"}],
          "questions": [{"id": "QX-1", "text": "Where does the board export live?", "waiting_on": "@olli"}],
          "updates": [{"at": "2026-11-30", "by": "Mira", "text": "Sign-in shipped to staging (S1-1)"}]}
UPDATES_MD = "# Updates\n\n## 2026-11-29\n\n- Reports export started (Olli)\n\n## 2026-11-27\n\n- Kick-off\n"
UPDATE_DAY = "# Thursday\n\nThe import endpoint is half done; S1-2 waits on review.\n"


def talk_files(root: Path) -> None:
    sf.write(root, {"QUESTIONS.md": QUESTIONS_MD, "questions.jsonl": QUESTIONS_JSONL,
                    "board-export.json": json.dumps(EXPORT), "UPDATES.md": UPDATES_MD,
                    "updates/2026-12-01.md": UPDATE_DAY})


class DetectTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.root = Path(tempfile.mkdtemp(dir=self.tmp))
        talk_files(self.root)
        files = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]
        self.found = work_talk.detect(self.root, files)

    def q(self, qid):
        return next(x for x in self.found["questions"] if x["id"] == qid)

    def test_FR_STA1_AC_16_the_scan_reads_the_projects_own_questions_and_says_whom_each_waits_on(self):
        self.assertEqual((self.q("Q-1")["waiting_on"], self.q("Q-1")["waiting_kind"]), ("Mira", "person"))
        self.assertEqual(self.q("Q-1")["refs"], ["S1-3"])
        self.assertEqual(self.q("Q-1")["path"], "QUESTIONS.md")
        self.assertEqual(self.q("Q-1")["line"], 5)
        self.assertEqual(self.q("Q-2")["waiting_kind"], "persona")
        self.assertEqual(self.q("Q-4")["waiting_kind"], "agent")
        self.assertEqual((self.q("QJ-1")["waiting_on"], self.q("QJ-1")["waiting_kind"]), ("codex", "agent"))
        self.assertEqual(self.q("QX-1")["waiting_on"], "@olli")
        self.assertEqual(self.q("QJ-1")["asked_at"], "2026-11-29")

    def test_FR_STA1_AC_16_whom_a_question_waits_on_is_not_said_when_unknown_never_guessed(self):
        box = next(x for x in self.found["questions"] if x["text"].startswith("Who signs off"))
        self.assertIsNone(box["waiting_on"])
        self.assertEqual(box["waiting_kind"], "unknown")
        self.assertEqual(work_talk.resolve(""), (None, "unknown"))
        self.assertEqual(work_talk.resolve("the agent")[1], "agent")
        self.assertEqual(work_talk.resolve("developers")[1], "persona")

    def test_FR_STA1_AC_16_an_answered_question_is_never_counted_open(self):
        self.assertEqual(self.q("Q-3")["status"], "answered")
        self.assertEqual(self.q("QJ-2")["status"], "answered")
        old = next(x for x in self.found["questions"] if x["text"].startswith("Do we keep"))
        self.assertEqual((old["status"], old["waiting_on"]), ("answered", "Mira"))
        talk = work_talk.on_board({"questions": self.found["questions"], "updates": []})
        self.assertEqual(talk["open"], 6)
        self.assertEqual(talk["answered"], 3)
        mira = next(g for g in talk["questions_by_whom"] if g["who"] == "Mira")
        self.assertEqual((mira["open"], mira["oldest_at"]), (1, "2026-11-20"))
        self.assertEqual(talk["questions_by_whom"][-1]["who"], work_talk.NOT_SAID)

    def test_FR_STA1_AC_22_the_updates_feed_is_read_newest_first_with_who_and_where(self):
        ups = self.found["updates"]
        self.assertEqual([u["at"] for u in ups[:3]], ["2026-12-01", "2026-11-30", "2026-11-29"])
        self.assertIn("S1-2", ups[0]["refs"])
        self.assertEqual((ups[1]["by"], ups[1]["path"]), ("Mira", "board-export.json"))
        self.assertEqual((ups[2]["by"], ups[2]["path"], ups[2]["line"]), ("Olli", "UPDATES.md", 5))
        self.assertTrue(all(len(u["text"]) <= work_talk.TEXT for u in ups))

    def test_FR_STA1_AC_16_caps_hold_on_a_large_log(self):
        big = Path(tempfile.mkdtemp(dir=self.tmp))
        rows = [{"id": f"Q-{i}", "question": f"Question {i}?", "to": "Mira"} for i in range(700)]
        (big / "open_questions.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        (big / "feed.jsonl").write_text("\n".join(json.dumps({"at": f"2026-01-{i % 28 + 1:02d}", "text": f"u{i}"})
                                                  for i in range(400)), encoding="utf-8")
        got = work_talk.detect(big, ["open_questions.jsonl", "feed.jsonl"])
        self.assertEqual(len(got["questions"]), work_talk.MAX_QUESTIONS)
        self.assertEqual(len(got["updates"]), work_talk.MAX_UPDATES)
        self.assertEqual(work_talk.detect(big, ["feedback.jsonl"])["updates"], [])     # feedback is not a feed


class BoardTalkTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)

    def scan(self):
        return project_scan.scan(self.p, home=self.home, **DANA)

    def test_FR_STA1_AC_22_no_questions_log_or_feed_is_not_measured_with_how_never_zero(self):
        self.scan()
        talk = organic_board.board(self.p)["talk"]
        self.assertFalse(talk["measured"])
        self.assertIn("QUESTIONS.md", talk["how"])
        self.assertNotIn("open", talk)                        # no count at all: not measured is never 0
        out = board_talk_chat.answer(self.factory, "which questions are waiting?", self.p, "developer")
        self.assertIn("not measured", out["answer"])
        never = organic_board.board(self.factory.new_project("Empty", mode="mixed", maturity="demo"))
        self.assertFalse(never["talk"]["measured"])

    def test_FR_STA1_AC_16_scan_to_board_groups_open_questions_by_whom_with_source(self):
        talk_files(self.main)
        sf.git(self.main, "add", "-A")
        self.scan()
        b = organic_board.board(self.p)
        talk = b["talk"]
        self.assertTrue(talk["measured"])
        whom = {g["who"]: g for g in talk["questions_by_whom"]}
        self.assertEqual(whom["Mira"]["open"], 1)
        self.assertEqual(whom["Claude Code"]["kind"], "agent")
        self.assertEqual(whom["Mira"]["items"][0]["root"], "main")
        self.assertEqual(talk["updates"][0]["at"], "2026-12-01")
        self.assertLessEqual(len(talk["updates"]), 20)

    def test_FR_STA1_AC_16_ask_rihma_says_whom_questions_wait_on_with_next_steps(self):
        from kernel import assistant

        talk_files(self.main)
        self.scan()
        out = assistant.ask(self.factory, "which questions are waiting?", persona="developer", project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("Mira", out["answer"])
        self.assertIn("QUESTIONS.md:5", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/board", "control": "board_questions_open"})
        ops = [p["args"]["op"] for p in out["propose"]]
        self.assertIn("nudge_agent", ops)                     # the agent a question waits on
        self.assertNotIn("scan_project", ops)                 # scanned just now: never a scan unasked
        named = board_talk_chat.answer(self.factory, "what is waiting on Olli?", self.p, "developer")
        self.assertIn("@olli", named["answer"])
        self.assertNotIn("Mira", named["answer"].split("\n", 1)[1])
        mine = board_talk_chat.answer(self.factory, "which questions wait on me?", self.p, "product_owner")
        self.assertIn("product owner", mine["answer"])
        fi = assistant.ask(self.factory, "mitä kysymyksiä odottaa?", persona="developer", project_id=self.p.pid)
        self.assertIn("Mira", fi["answer"])

    def test_FR_STA1_AC_16_ask_rihma_passes_person_for_questions_waiting_on_me(self):
        from kernel import assistant

        sf.write(self.main, {"QUESTIONS.md": (
            "| Id | Question | Waiting on | Status | Asked |\n"
            "|----|----------|------------|--------|-------|\n"
            "| Q-1 | Which region hosts the queue? | Dana Example | open | 2026-11-20 |\n"
            "| Q-2 | Which payment provider do we use? | Mira | open | 2026-11-21 |\n"
        )})
        self.scan()
        out = assistant.ask(self.factory, "which questions wait on me?", persona="developer", project_id=self.p.pid,
                            person="Dana Example")
        self.assertEqual(out["by"], "rule")
        self.assertIn("Dana Example", out["answer"])
        self.assertIn("Which region hosts the queue?", out["answer"])
        self.assertNotIn("No open question", out["answer"])
        self.assertNotIn("Mira", out["answer"])

    def test_FR_STA1_AC_16_board_talk_js_recognises_every_canonical_spaced_persona(self):
        from kernel.people import PERSONAS

        src = (Path(HERE).parent / "cockpit" / "static" / "board_talk.js").read_text(encoding="utf-8")
        for p in PERSONAS:
            spaced = p.replace("_", " ")
            if " " in spaced:
                self.assertIn(f'"{spaced}": "{p}"', src)
        self.assertIn('replace(/[-_]+/g, " ")', src)

    def test_FR_STA1_AC_22_ask_rihma_gives_the_latest_updates_and_proposes_a_scan_when_old(self):
        from kernel import assistant

        talk_files(self.main)
        self.scan()
        out = assistant.ask(self.factory, "what is the latest update on Bookings?", persona="developer",
                            project_id=self.p.pid)
        self.assertIn("2026-12-01", out["answer"])
        self.assertIn("updates/2026-12-01.md", out["answer"])
        self.assertEqual(out["navigate"]["control"], "board_updates_open")
        self.factory.clock.advance(days=2)
        old = board_talk_chat.answer(self.factory, "any updates?", self.p, "developer")
        self.assertIn("scan_project", [p["args"]["op"] for p in old["propose"]])
