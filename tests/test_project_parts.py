"""A project made of several repositories and folders (FR-PRT1): kernel/project_parts.py and Ask Rihma."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import ide_chat, project_parts  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402


def repo(path: Path, commits: int) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    for i in range(commits):
        (path / f"f{i}.txt").write_text(str(i), encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=path, check=True)
        subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", f"change {i}"], cwd=path, check=True)
    return path


class PartsTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.main = repo(root / "factoryctl", 2)
        self.deploy = repo(root / "azure-prep", 3)
        (self.deploy / "wip.txt").write_text("not committed", encoding="utf-8")
        self.run = self.main / "build" / "run-2"                     # a git-ignored build run: read as a folder
        self.run.mkdir(parents=True)
        (self.run / "GATE-1.md").write_text("gate", encoding="utf-8")
        (self.main / ".gitignore").write_text("build/\n", encoding="utf-8")
        self.project = self.new(title="softwarefactory")
        self.project.update_meta(upstream=str(self.main))

    def test_FR_PRT1_AC_1_parts_are_added_signed_and_read_where_they_are(self):
        added = project_parts.add(self.project, str(self.deploy), label="azure prep", person="Aino",
                                  persona="developer")
        self.assertEqual(added["kind"], "git")
        self.assertEqual(project_parts.add(self.project, str(self.run), person="Aino", persona="developer")["kind"],
                         "folder")
        rows = {r["label"]: r for r in project_parts.status(self.project)}
        self.assertTrue(rows["main"]["main"])
        self.assertEqual(rows["main"]["commits_recent"], 2)
        self.assertEqual((rows["azure prep"]["commits_recent"], rows["azure prep"]["uncommitted"]), (3, 1))
        self.assertEqual(rows["run-2"]["newest"], ["GATE-1.md"])
        said = project_parts.summary(self.project)
        self.assertIn("azure prep", said)
        self.assertIn("GATE-1.md", said)
        kinds = [r["event"]["kind"] for r in self.project.ledger().records()]
        self.assertEqual(kinds.count("part_added"), 2)
        self.assertEqual(project_parts.remove(self.project, str(self.run), person="Aino", persona="developer")["parts"], 1)

    def test_FR_PRT1_AC_1_a_folder_untracked_inside_another_repository_is_read_as_a_folder(self):
        holder = self.main / "x-test-runner" / "build-run"      # kept under a repository that never tracked it
        (holder / ".cursor" / "rules").mkdir(parents=True)
        (holder / "AGENTS.md").write_text("Run the tests: `pytest`\n", encoding="utf-8")
        added = project_parts.add(self.project, str(holder), person="Aino", persona="developer")
        self.assertEqual(added["kind"], "folder", "nothing of it is in the holder's commits: its files are read")
        from kernel import agent_rules

        agent_rules.clear_cache()
        part = next(s for s in agent_rules.part_sources(self.project) if s["label"] == "build-run")
        self.assertEqual(sum(part["counts"].values()), 1)
        tracked = self.main / "src"
        tracked.mkdir()
        (tracked / "AGENTS.md").write_text("Run `make`\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A", "src"], cwd=self.main, check=True)
        subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "src"], cwd=self.main, check=True)
        self.assertEqual(project_parts._kind(tracked), "git", "a tracked folder of a repository is read from git")

    def test_FR_PRT1_AC_2_refused_a_non_person_a_missing_folder_the_main_source_and_a_part_twice(self):
        with self.assertRaises(DecisionRefused):
            project_parts.add(self.project, str(self.deploy), person="factory", persona="developer")
        for path in (str(self.tmp / "nowhere"), str(self.main)):
            with self.assertRaises(ValueError, msg=path):
                project_parts.add(self.project, path, person="Aino", persona="developer")
        project_parts.add(self.project, str(self.deploy), person="Aino", persona="developer")
        with self.assertRaises(ValueError):
            project_parts.add(self.project, str(self.deploy), person="Aino", persona="developer")

    def test_FR_PRT1_AC_3_ask_rihma_proposes_a_part_and_says_where_work_happened(self):
        got = ide_chat.answer(self.factory, f"add {self.deploy} as a part of this project", self.project, "developer")
        self.assertEqual(got["propose"][0]["args"]["op"], "add_part")
        self.assertEqual(got["propose"][0]["args"]["path"], str(self.deploy))
        where = ide_chat.answer(self.factory, "where did work happen this week?", self.project, "developer")
        self.assertIn("part by part", where["answer"])


if __name__ == "__main__":
    unittest.main()
