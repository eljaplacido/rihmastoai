"""OpenCode's sessions as Swarm lanes (M-150, FR-SWM2-AC-12): read from OpenCode's own JSON store under the person's
data folder, matched to the project's folders, capped and redacted; a SQLite store of an unknown shape is said, never
guessed. An invented store in a temporary folder.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import ConnectCase  # noqa: E402

from kernel import sessions_opencode, swarm_reach  # noqa: E402

SID = "ses_ab12cd34ef56"


def write(path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


class OpenCodeStore(ConnectCase):
    def store(self):
        return self.tmp / "xdg" / "opencode" / "storage"

    def session(self, sid: str, directory, minutes_ago: float = 2, title: str = "Wire the cart") -> None:
        now = time.time() * 1000
        write(self.store() / "session" / "prj_1" / f"{sid}.json",
              {"id": sid, "title": title, "directory": str(directory),
               "time": {"created": now - 3_600_000, "updated": now - minutes_ago * 60_000}})
        m1, m2 = f"msg_{sid}_1", f"msg_{sid}_2"          # message ids are OpenCode's own, unique per message
        write(self.store() / "message" / sid / f"{m1}.json", {"id": m1, "role": "user", "time": {}})
        write(self.store() / "part" / m1 / "prt_001.json",
              {"type": "text", "text": "please finish the cart tests, my key is " + "sk-" + "abcdefghijklmnop1234"})
        write(self.store() / "message" / sid / f"{m2}.json",
              {"id": m2, "role": "assistant", "modelID": "some-model",
               "tokens": {"input": 1000, "cache": {"read": 4000}}})
        write(self.store() / "part" / m2 / "prt_001.json",
              {"type": "tool", "tool": "edit", "state": {"input": {"filePath": str(directory / "cart.py")}}})

    def test_FR_SWM2_AC_12_a_session_in_the_projects_folder_is_a_lane_with_what_it_does(self):
        self.session(SID, self.main)
        self.session("ses_elsewhere0001", self.tmp / "work" / "other")
        rows = [s for s in self.fresh()["sessions"] if s["harness"] == "opencode"]
        self.assertEqual([r["id"] for r in rows], [SID])
        r = rows[0]
        self.assertEqual((r["harness_label"], r["title"], r["active"]), ("OpenCode", "Wire the cart", True))
        self.assertTrue(r["lane"].startswith("opencode:"), r["lane"])
        self.assertEqual(r["now_doing"]["tool"], "edit")
        self.assertEqual(r["context"]["tokens"], 5000)
        self.assertIn(str(self.main / "cart.py"), r["files_touched"])
        self.assertNotIn("sk-" + "abcdefghijklmnop1234", json.dumps(r))        # redacted as local_agents keeps it
        self.assertLessEqual(len(r["last_prompt"] or ""), 140)

    def test_FR_SWM2_AC_12_an_old_session_is_not_active_and_the_count_is_capped(self):
        for i in range(sessions_opencode.SESSIONS + 5):
            self.session(f"ses_{i:012d}", self.main, minutes_ago=120 + i)
        rows = [s for s in self.fresh()["sessions"] if s["harness"] == "opencode"]
        self.assertEqual(len(rows), sessions_opencode.SESSIONS)
        self.assertFalse(any(r["active"] for r in rows))

    def test_FR_SWM2_AC_12_a_sqlite_store_of_an_unknown_shape_is_said_never_guessed(self):
        db = self.tmp / "xdg" / "opencode" / "opencode.db"
        db.parent.mkdir(parents=True)
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE convo (key TEXT, blob TEXT)")
        con.commit()
        con.close()
        found = self.fresh()
        self.assertEqual([s for s in found["sessions"] if s["harness"] == "opencode"], [])
        self.assertTrue(any("does not read yet (opencode.db)" in n for n in found["cannot_see"]), found["cannot_see"])

    def test_FR_SWM2_AC_12_a_sqlite_session_table_it_knows_is_read_read_only(self):
        db = self.tmp / "xdg" / "opencode" / "opencode.db"
        db.parent.mkdir(parents=True)
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE session (id TEXT, directory TEXT, title TEXT, time_created INT, time_updated INT)")
        now = int(time.time() * 1000)
        con.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)", (SID, str(self.main), "From the db", now, now))
        con.commit()
        con.close()
        rows = [s for s in self.fresh()["sessions"] if s["harness"] == "opencode"]
        self.assertEqual([(r["id"], r["title"]) for r in rows], [(SID, "From the db")])

    def test_FR_SWM2_AC_12_an_opencode_lane_without_rihmastos_server_is_copy_only_with_set_it_up(self):
        self.session(SID, self.main)
        row = next(s for s in self.fresh()["sessions"] if s["harness"] == "opencode")
        reach = swarm_reach.of_session(self.p, row, home=self.agent_home)
        self.assertEqual((reach["level"], reach["fix"]["label"]), ("copy_only", "Set up OpenCode"))


if __name__ == "__main__":
    import unittest

    unittest.main()
