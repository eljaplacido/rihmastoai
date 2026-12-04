"""FR-SWM1 (SW-swarm-4, M-316): a Codex or Cursor session's last active time is its own last recorded entry, not the
time its file was last written. A copy, a sync, or Cursor only opening the folder again rewrites the files at once;
the entries inside keep when the agent really worked. Generic folders and made-up session ids only."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from kernel import local_agents as la  # noqa: E402

NOW = dt.datetime(2026, 12, 2, 17, 0, tzinfo=dt.UTC)
OLD = NOW - dt.timedelta(days=2, hours=8)
SID = "0c0c0c0c-0000-4000-8000-000000000001"


def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def said(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def touch(path: Path, t: dt.datetime) -> None:
    os.utime(path, (t.timestamp(), t.timestamp()))


class SessionTimeCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.home, self.appdata, self.repo = root / "home", root / "appdata", root / "work" / "shop"
        self.repo.mkdir(parents=True)
        self.home.mkdir()


class CodexTest(SessionTimeCase):
    def rollout(self, rows: list[dict]) -> Path:
        day = self.home / ".codex" / "sessions" / "2026" / "11" / "30"
        day.mkdir(parents=True)
        path = day / f"rollout-2026-11-30T09-00-00-{SID}.jsonl"
        head = {"timestamp": iso(OLD - dt.timedelta(hours=1)), "type": "session_meta",
                "payload": {"id": SID, "cwd": str(self.repo), "git": {"branch": "main"}}}
        path.write_text("\n".join(json.dumps(r) for r in [head, *rows]) + "\n", encoding="utf-8", newline="\n")
        touch(path, NOW)                                                  # freshly written: copied or synced now
        return path

    def test_FR_SWM1_AC_14_a_codex_session_is_last_active_at_its_last_entry_not_its_files_time(self):
        self.rollout([{"timestamp": iso(OLD - dt.timedelta(minutes=5)), "type": "event_msg",
                       "payload": {"type": "user_message", "message": "add the loan form"}},
                      {"timestamp": iso(OLD), "type": "response_item", "payload": {"type": "message"}},
                      # a row written when the session is only listed or resumed later says nothing of work
                      {"timestamp": iso(NOW), "type": "turn_context", "payload": {"cwd": str(self.repo)}}])
        got = la.scan_codex(self.repo, home=self.home, now=NOW.timestamp())
        [s] = got["sessions"]
        self.assertEqual(s["last_active_at"], said(OLD))
        self.assertFalse(s["active"])
        self.assertEqual(got["active"], 0)
        self.assertEqual(s["last_active_basis"], "entry")

    def test_FR_SWM1_AC_14_a_codex_session_whose_last_row_is_large_is_still_read_by_its_entries(self):
        big = {"timestamp": iso(OLD), "type": "response_item",
               "payload": {"type": "function_call_output", "output": "x" * 20_000}}
        self.rollout([{"timestamp": iso(OLD - dt.timedelta(minutes=5)), "type": "response_item",
                       "payload": {"type": "message"}}, big])
        [s] = la.scan_codex(self.repo, home=self.home, now=NOW.timestamp())["sessions"]
        self.assertFalse(s["active"])
        self.assertEqual(s["last_active_basis"], "entry")
        self.assertEqual(s["last_active_at"], said(OLD))

    def test_FR_SWM1_AC_14_a_large_last_work_row_then_a_small_later_listing_row_is_last_active_at_the_work(self):
        big = {"timestamp": iso(OLD), "type": "response_item",
               "payload": {"type": "function_call_output", "output": "x" * 20_000}}
        self.rollout([big, {"timestamp": iso(NOW), "type": "turn_context", "payload": {"cwd": str(self.repo)}}])
        [s] = la.scan_codex(self.repo, home=self.home, now=NOW.timestamp())["sessions"]
        self.assertEqual((s["last_active_at"], s["active"], s["last_active_basis"]), (said(OLD), False, "entry"))

    def test_FR_SWM1_AC_14_a_codex_session_with_no_entry_time_falls_back_to_its_files_time_and_says_so(self):
        path = self.rollout([{"type": "response_item", "payload": {"type": "message"}}])
        path.write_text(json.dumps({"type": "session_meta", "payload": {"id": SID, "cwd": str(self.repo)}}) + "\n",
                        encoding="utf-8", newline="\n")
        touch(path, NOW)
        [s] = la.scan_codex(self.repo, home=self.home, now=NOW.timestamp())["sessions"]
        self.assertEqual(s["last_active_at"], said(NOW))
        self.assertTrue(s["active"])
        self.assertEqual(s["last_active_basis"], "file time")


class CursorTest(SessionTimeCase):
    def workspace(self) -> Path:
        ws = self.appdata / "Cursor" / "User" / "workspaceStorage" / "a1b2c3"
        ws.mkdir(parents=True)
        (ws / "workspace.json").write_text(json.dumps({"folder": self.repo.resolve().as_uri()}), encoding="utf-8")
        db = ws / "state.vscdb"
        db.write_bytes(b"")
        touch(db, NOW)                                     # rewritten whenever Cursor merely opens the folder
        return ws

    def transcripts(self) -> Path:
        d = self.home / ".cursor" / "projects" / la._cursor_slug(self.repo) / "agent-transcripts"
        d.mkdir(parents=True)
        return d

    def test_FR_SWM1_AC_14_a_cursor_workspace_is_last_active_at_its_newest_transcripts_last_entry(self):
        self.workspace()
        d = self.transcripts()
        old = d / "first.jsonl"
        old.write_text(json.dumps({"role": "user", "timestamp": iso(OLD - dt.timedelta(days=1))}) + "\n",
                       encoding="utf-8")
        touch(old, OLD - dt.timedelta(days=1))
        newest = d / "second.jsonl"
        newest.write_text("\n".join(json.dumps(r) for r in (
            {"role": "user", "timestamp": iso(OLD - dt.timedelta(minutes=3))},
            {"role": "assistant", "timestamp": iso(OLD)})) + "\n", encoding="utf-8")
        touch(newest, NOW)                                 # copied or synced now
        got = la.scan_cursor(self.repo, home=self.home, appdata=self.appdata, now=NOW.timestamp())
        [s] = got["sessions"]
        self.assertEqual(s["last_active_at"], said(OLD))
        self.assertFalse(s["active"])
        self.assertEqual(s["last_active_basis"], "entry")

    def test_FR_SWM1_AC_14_a_cursor_workspace_with_no_transcript_says_its_time_is_the_files(self):
        self.workspace()
        [s] = la.scan_cursor(self.repo, home=self.home, appdata=self.appdata, now=NOW.timestamp())["sessions"]
        self.assertEqual(s["last_active_at"], said(NOW))
        self.assertEqual(s["last_active_basis"], "file time")


if __name__ == "__main__":
    unittest.main()
