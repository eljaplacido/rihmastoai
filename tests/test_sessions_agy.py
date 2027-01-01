"""The Antigravity CLI's conversations as Swarm lanes (M-150, FR-SWM2-AC-12): its brain markdown matched to the
project by the files it links, its to-do checklist as the lane's to-dos; a conversation naming no file of the project
is left out and counted; the binary conversation file is never read, only when it changed. Invented folders only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import ConnectCase  # noqa: E402

from kernel import sessions_agy  # noqa: E402

CID = "a9e1c0de-0000-4000-8000-0000000000aa"


class AgyBrain(ConnectCase):
    def brain(self, cid: str, plan: str, task: str = "") -> None:
        folder = self.agent_home / ".gemini" / "antigravity" / "brain" / cid
        folder.mkdir(parents=True)
        (folder / "implementation_plan.md").write_text(plan, encoding="utf-8")
        if task:
            (folder / "task.md").write_text(task, encoding="utf-8")
        pb = self.agent_home / ".gemini" / "antigravity" / "conversations" / f"{cid}.pb"
        pb.parent.mkdir(parents=True, exist_ok=True)
        pb.write_bytes(b"\x00\x01binary")

    def test_FR_SWM2_AC_12_a_conversation_linking_the_projects_files_is_a_lane_with_its_todos(self):
        link = (self.main / "cart.py").as_uri()
        self.brain(CID, f"# Build the cart\n\nChange [cart.py]({link}).\n",
                   "- [x] Read the code\n- [/] Wire the cart\n- [ ] Write the tests\n")
        rows = [s for s in self.fresh()["sessions"] if s["harness"] == "agy"]
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["title"], r["matched_by"], r["harness_label"]),
                         ("Build the cart", "file links in its plan", "Antigravity CLI"))
        self.assertEqual(r["todos"], [{"content": "Read the code", "status": "completed"},
                                      {"content": "Wire the cart", "status": "in_progress"},
                                      {"content": "Write the tests", "status": "pending"}])
        self.assertTrue(r["active"])

    def test_FR_SWM2_AC_12_a_conversation_of_another_folder_is_left_out_and_counted(self):
        self.brain(CID, "# Elsewhere\n\nSee /srv/other/app.py\n")
        found = self.fresh()
        self.assertEqual([s for s in found["sessions"] if s["harness"] == "agy"], [])
        self.assertTrue(any("1 Antigravity conversation(s)" in n for n in found["cannot_see"]), found["cannot_see"])

    def test_FR_SWM2_AC_12_the_binary_conversation_is_never_opened(self):
        self.brain(CID, f"# Plan\n\n{self.main / 'cart.py'}\n")
        real_open, real_path_open = open, Path.open

        def guarded(path, *a, **k):
            self.assertFalse(str(path).endswith(".pb"), path)
            return real_open(path, *a, **k)

        def path_guarded(path, *a, **k):
            self.assertFalse(str(path).endswith(".pb"), path)
            return real_path_open(path, *a, **k)

        with mock.patch("builtins.open", guarded), mock.patch.object(Path, "open", path_guarded):
            rows, _ = sessions_agy.read([{"path": str(self.main), "label": "main", "here": True}], self.agent_home, 0)
        self.assertEqual(len(rows), 1)
        self.assertTrue(os.path.getsize(self.agent_home / ".gemini" / "antigravity" / "conversations" / f"{CID}.pb"))

    def test_FR_SWM2_AC_12_antigravity_cli_folder_conversations_are_read_and_installed_detected(self):
        from kernel import agent_sessions

        cid = "c11c0de0-0000-4000-8000-0000000000bb"
        folder = self.agent_home / ".gemini" / "antigravity-cli" / "brain" / cid
        folder.mkdir(parents=True)
        (folder / "implementation_plan.md").write_text(f"# CLI audit\n\nEdit {self.main / 'app.py'}\n",
                                                       encoding="utf-8")
        (folder / "task.md").write_text("- [x] Inspect\n- [ ] Fix\n", encoding="utf-8")
        pb = self.agent_home / ".gemini" / "antigravity-cli" / "conversations" / f"{cid}.pb"
        pb.parent.mkdir(parents=True, exist_ok=True)
        pb.write_bytes(b"\x00\x01binary")
        self.assertTrue(agent_sessions.installed(self.agent_home)["agy"])
        rows, _ = sessions_agy.read([{"path": str(self.main), "label": "main", "here": True}], self.agent_home, 0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "CLI audit")
        self.assertEqual(rows[0]["todos"], [{"content": "Inspect", "status": "completed"},
                                            {"content": "Fix", "status": "pending"}])

    def test_FR_SWM2_AC_12_antigravity_cli_named_artifact_and_transcript_mtime_are_read(self):
        cli_cid = "4ccb6e65-0000-4000-8000-0000000000bb"
        folder = self.agent_home / ".gemini" / "antigravity-cli" / "brain" / cli_cid
        folder.mkdir(parents=True)
        link = (self.main / "cart.py").as_uri()
        (folder / "AUDIT_REPORT.md").write_text(f"# Audit Report\n\nChecked [cart.py]({link}).\n", encoding="utf-8")
        transcript = folder / ".system_generated" / "logs" / "transcript.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text('{"secret":"never_opened"}\n', encoding="utf-8")
        real_open, real_path_open = open, Path.open

        def guarded(path, *a, **k):
            self.assertFalse(str(path).endswith("transcript.jsonl"), path)
            return real_open(path, *a, **k)

        def path_guarded(path, *a, **k):
            self.assertFalse(str(path).endswith("transcript.jsonl"), path)
            return real_path_open(path, *a, **k)

        with mock.patch("builtins.open", guarded), mock.patch.object(Path, "open", path_guarded):
            found = self.fresh()
        rows = [s for s in found["sessions"] if s["harness"] == "agy"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Audit Report")
        self.assertTrue(rows[0]["active"])
        self.assertTrue(found["installed"]["agy"])

    def test_FR_SWM2_AC_12_duplicate_conversation_ids_across_roots_are_deduplicated(self):
        link = (self.main / "cart.py").as_uri()
        self.brain(CID, f"# Desktop Copy\n\nSee [cart.py]({link}).\n")
        cli_folder = self.agent_home / ".gemini" / "antigravity-cli" / "brain" / CID
        cli_folder.mkdir(parents=True)
        (cli_folder / "implementation_plan.md").write_text(f"# CLI Copy\n\nSee [cart.py]({link}).\n", encoding="utf-8")
        os.utime(cli_folder, None)
        found = self.fresh()
        rows = [s for s in found["sessions"] if s["harness"] == "agy"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], CID)


if __name__ == "__main__":
    import unittest

    unittest.main()
