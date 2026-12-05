"""Plug in a folder of documents that a git repository ignores (FR-RPJ1 AC-15, M-102).

A folder inside a repository that ignores it is held by no commit: it is not a git repository for adoption, so the
walkthrough offers its documents to track (never "a git repository"), the scan says how it is taken, and adopting
it as documents takes a snapshot of them.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from walkthrough_fakes import allow_roots  # noqa: E402

from kernel import adopt, material_adopt, material_git  # noqa: E402
from kernel import walkthrough as wk  # noqa: E402

P, R = "Aino Example", "developer"


def git(path: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=path, check=True, capture_output=True)


def repo_with_ignored_notes(root: Path) -> Path:
    """A small code repository whose .gitignore keeps out notes/, a folder of documents only."""
    root.mkdir(parents=True)
    (root / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (root / ".gitignore").write_text("notes/\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "first")
    notes = root / "notes"
    notes.mkdir()
    (notes / "plan.md").write_text("# Buoy survey\n\nWe measure the drift of three buoys each week and write down "
                                   "what we learned.\n" * 4, encoding="utf-8")
    (notes / "results.md").write_text("# Week 1\n\nBuoy A drifted 12 m north.\n", encoding="utf-8")
    return notes


class IgnoredDocumentsTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        allow_roots(self, self.tmp)
        self.notes = repo_with_ignored_notes(self.tmp / "survey")

    def say(self, w: dict, text: str | None = None, **kw) -> dict:
        return wk.reply(self.factory, w["id"], person=P, persona=R, **({"text": text} if text else kw))

    def test_FR_RPJ1_AC_15_an_ignored_documents_folder_is_tracked_not_taken_as_a_git_repository(self) -> None:
        self.assertFalse(material_git.held_by_git(self.notes))
        self.assertTrue(material_git.ignored_in_repo(self.notes))
        self.assertTrue(material_git.held_by_git(self.notes.parent))
        self.assertFalse(material_git.ignored_in_repo(self.notes.parent))
        self.assertFalse(material_adopt.is_git(self.notes))
        self.assertEqual(adopt.check_source(str(self.notes))[0], "folder")

        w = wk.start(self.factory, "plug_in", person=P, persona=R)
        w = self.say(w, str(self.notes))
        scan = next(m["scan"] for m in w["messages"] if m.get("scan"))
        self.assertFalse(scan["git"])
        self.assertEqual(w["step"], "nocode")                     # documents to track, or a new project
        w = self.say(w, choice="track")
        w = self.say(w, choice="default")
        w = self.say(w, choice="no")
        w = self.say(w, choice="none")
        self.assertEqual(w["step"], "confirm")
        prop = wk.proposal(w)
        self.assertTrue(prop["args"]["documents"])
        self.assertNotIn("(a git repository)", prop["lines"][0])

        def run(p: dict) -> dict:
            a = p["args"]
            made = adopt.adopt(self.factory, a["title"], source=a["source"], intent=a["intent"], person=P,
                               persona=R, documents=bool(a.get("documents")),
                               maturity=a.get("maturity") or "production", suite_timeout=1)
            return {"job": {"id": None, "state": "done", "made": made.pid}}

        wk.confirm(self.factory, w["id"], person=P, persona=R, run=run)
        project = self.factory.project(wk.get(self.factory, w["id"])["data"]["project"])
        self.assertEqual(project.read("adopted.json")["took"], "documents")
        self.assertTrue((self.notes / "plan.md").exists())        # the person's folder is unchanged


if __name__ == "__main__":
    unittest.main()
