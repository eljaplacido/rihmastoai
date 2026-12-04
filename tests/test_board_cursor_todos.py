"""Cursor sessions' open to-dos reach the organic Board like Claude Code's (FR-STA1-AC-14, kernel/cursor_work.py).

A stand-in home (tests/status_fakes.py) gets Cursor's own transcript folder for the project's main folder,
``.cursor/projects/<slug>/agent-transcripts``, in both layouts Cursor writes (``<id>/<id>.jsonl`` and ``<id>.jsonl``),
with ``TodoWrite`` and ``todo_write`` calls that replace (merge false) and update (merge true) the list. Every
folder and session here is invented in a temp folder; nothing reads the person's own home.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import datetime as dt  # noqa: E402

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_project_origin import tree_hash  # noqa: E402

from kernel import cursor_work, organic_board, project_origin, project_scan, session_work, status_chat  # noqa: E402
from kernel.local_agents import _cursor_slug  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

NESTED, FLAT = "c0ffee00", "beefcafe"       # short: Cursor's folder name repeats the whole project path


def _row(name: str, inp: dict) -> str:
    return json.dumps({"role": "assistant", "message": {"content": [
        {"type": "text", "text": "Updating the plan"}, {"type": "tool_use", "name": name, "input": inp}]}})


def _todo(i: str, content: str | None, status: str) -> dict:
    return {"id": i, "status": status, **({"content": content} if content else {})}


def write_transcript(path: Path, rows: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    head = json.dumps({"role": "user", "message": {"content": [{"type": "text", "text": "Start the cart"}]}})
    path.write_text("\n".join([head, *rows]) + "\n", encoding="utf-8")
    return path


class CursorTodosCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.factory.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        project_origin.clear_cache()
        self.p, self.main, self.run, self.home = sf.project(self.factory, self.tmp)   # tests/status_fakes.py
        env = mock.patch.dict(os.environ, {project_scan.SESSIONS_HOME: str(self.home),
                                           "APPDATA": str(self.tmp / "appdata")})
        env.start()
        self.addCleanup(env.stop)
        self.cursor_dir = self.home / ".cursor" / "projects" / _cursor_slug(self.main)
        base = self.cursor_dir / "agent-transcripts"
        # nested layout, TodoWrite: a list, then two merges that start one item and finish or cancel the others
        self.nested = write_transcript(base / NESTED / f"{NESTED}.jsonl", [
            _row("TodoWrite", {"merge": False, "todos": [_todo("1", "Wire the cart to the price service", "pending"),
                                                          _todo("2", "Write the cart tests", "pending"),
                                                          _todo("4", "Document the cart API", "pending")]}),
            _row("TodoWrite", {"merge": True, "todos": [_todo("1", None, "in_progress")]}),
            _row("TodoWrite", {"merge": True, "todos": [_todo("2", None, "completed"),
                                                         _todo("3", "Ship the cart flag", "cancelled")]}),
        ])
        # flat layout, todo_write: a list replaced by a new one (merge false)
        self.flat = write_transcript(base / f"{FLAT}.jsonl", [
            _row("todo_write", {"merge": False, "todos": [_todo("a", "An old plan nobody kept", "pending")]}),
            _row("todo_write", {"merge": False, "todos": [_todo("b", "Fix the price rounding", "pending"),
                                                           _todo("c", "Remove the old flag", "completed")]}),
        ])

    def scan(self, project=None):
        return project_scan.scan(project or self.p, person="Dana Example", persona="developer")   # home from the env


class CursorTodosTest(CursorTodosCase):
    def test_FR_STA1_AC_14_todowrite_and_todo_write_with_merge_give_the_current_open_list(self):
        self.assertEqual(cursor_work.todos_of(self.nested), [
            {"title": "Wire the cart to the price service", "status": "in_progress"},
            {"title": "Document the cart API", "status": "pending"}])
        self.assertEqual(cursor_work.todos_of(self.flat), [{"title": "Fix the price rounding", "status": "pending"}])
        self.assertEqual({p.name for p in cursor_work.transcripts(self.cursor_dir)},
                         {f"{NESTED}.jsonl", f"{FLAT}.jsonl"})          # both layouts

    def test_FR_STA1_AC_14_the_scan_puts_cursor_to_dos_on_the_board_with_their_tool_session_and_freshness(self):
        out = self.scan()
        cards = {c["title"]: c for c in organic_board.board(self.p)["cards"]
                 if c["source"]["kind"] == "session_todo"}
        wire = cards["Wire the cart to the price service"]
        self.assertEqual((wire["tool"], wire["session"], wire["column"]), ("cursor", NESTED, "in_progress"))
        self.assertEqual(wire["source"]["said"], "a Cursor session's to-do list")
        self.assertEqual(wire["source"]["path"], str(self.nested))
        self.assertTrue(wire["at"])
        self.assertEqual(wire["confidence"], "high")                         # written just now
        rounding = cards["Fix the price rounding"]
        self.assertEqual((rounding["tool"], rounding["session"], rounding["column"]), ("cursor", FLAT, "backlog"))
        claude = [c for c in cards.values() if c.get("tool") == "claude-code"]
        self.assertTrue(claude)                                              # Claude Code's still there, named
        self.assertEqual({c["source"]["said"] for c in claude}, {"a Claude Code session's to-do list"})
        rows = [r for r in out["sessions"]["read"] if r.get("tool") == "cursor"]
        self.assertEqual([(r["sessions"], r["todos"]) for r in rows], [(2, 3)])
        said = status_chat.answer(self.factory, "what is in progress on the board?", self.p, "developer")
        self.assertIn("Wire the cart to the price service (a Cursor session's to-do list", said["answer"])

    def test_FR_STA1_AC_14_completed_and_cancelled_to_dos_are_left_out(self):
        self.scan()
        titles = {c["title"] for c in organic_board.board(self.p, old=True)["cards"]}
        for gone in ("Write the cart tests", "Ship the cart flag", "Remove the old flag", "An old plan nobody kept"):
            self.assertNotIn(gone, titles)
        self.assertIn("Document the cart API", titles)

    def test_FR_STA1_AC_14_a_cursor_folder_without_transcripts_says_why_never_a_zero(self):
        empty = self.tmp / "cursor-empty"
        empty.mkdir()
        got = cursor_work.read({"transcripts": [{"dir": str(empty), "folder": "main", "path": str(self.main)}],
                                "found": [{"folder": "run 2", "path": str(self.run)}]})
        self.assertEqual(got["todos"], [])
        self.assertEqual([r["why"] for r in got["read"]], [cursor_work.NO_TRANSCRIPTS] * 2)
        self.assertTrue(all(r["tool"] == "cursor" for r in got["read"]))
        self.assertNotIn("0 open", " ".join(r["why"] for r in got["read"]))
        whole = session_work.read([], cursor={"transcripts": [{"dir": str(empty), "folder": "main"}]})
        self.assertEqual(whole["read"][0]["why"], cursor_work.NO_TRANSCRIPTS)
        self.assertEqual(session_work.read([], cursor=None)["read"], [])

    def test_FR_STA1_AC_14_the_scan_writes_nothing_in_the_cursor_folders(self):
        before = tree_hash(self.home / ".cursor")
        self.scan()
        self.assertEqual(tree_hash(self.home / ".cursor"), before)


if __name__ == "__main__":
    import unittest

    unittest.main()
